"""Project-owned PostgreSQL schedule and immutable audit/outbox; Mongo evidence."""
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
import psycopg
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from .fixtures import TECHS

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers(id text PRIMARY KEY, do_not_call boolean NOT NULL DEFAULT false);
CREATE TABLE IF NOT EXISTS technicians(id text PRIMARY KEY);
CREATE TABLE IF NOT EXISTS visits(id text PRIMARY KEY, customer_id text NOT NULL REFERENCES customers,
 technician text NOT NULL REFERENCES technicians, visit_day date NOT NULL, slot time NOT NULL,
 status text NOT NULL CHECK(status IN ('booked','held','cancelled','confirmed','waitlist_booked','pending_offer')));
-- Upgrade the check for existing isolated demo databases without changing rows.
DO $$ BEGIN
 IF EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='visits'::regclass AND conname='visits_status_check'
            AND position('pending_offer' IN pg_get_constraintdef(oid))=0) THEN
    ALTER TABLE visits DROP CONSTRAINT visits_status_check;
    ALTER TABLE visits ADD CONSTRAINT visits_status_check CHECK (status IN ('booked','held','cancelled','confirmed','waitlist_booked','pending_offer'));
 END IF;
END $$;
CREATE UNIQUE INDEX IF NOT EXISTS active_tech_slot ON visits(technician, visit_day,slot) WHERE status <> 'cancelled';
CREATE TABLE IF NOT EXISTS waiting_list(customer_id text PRIMARY KEY REFERENCES customers, priority int NOT NULL, ready boolean NOT NULL);
CREATE TABLE IF NOT EXISTS call_responses(case_id text PRIMARY KEY, visit_id text NOT NULL REFERENCES visits,
 choice text, call_status text NOT NULL, decision text NOT NULL, reason text NOT NULL);
-- Historical calls deliberately reference the synthetic visit ID as text, not the replaceable demo snapshot.
CREATE TABLE IF NOT EXISTS call_events(event_id uuid PRIMARY KEY, case_id text NOT NULL, visit_id text NOT NULL,
 choice text, call_status text NOT NULL, decision text NOT NULL, reason text NOT NULL, recorded_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS audit_outbox(event_id uuid PRIMARY KEY REFERENCES call_events, document jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), delivered boolean NOT NULL DEFAULT false);
CREATE INDEX IF NOT EXISTS outbox_pending ON audit_outbox(created_at,event_id) WHERE NOT delivered;
"""
SCHEDULE_SQL = """SELECT technician, to_char(slot,'HH24:MI') AS slot, id, customer_id,status
 FROM visits WHERE visit_day = CURRENT_DATE + 1 AND status <> 'cancelled' ORDER BY technician,slot"""
HUMAN_QUERY={"human":True}
ROOT=Path(__file__).resolve().parent.parent
PG_URIS={"postgresql://localhost:55432/shramii_demo","postgresql://127.0.0.1:55432/shramii_demo"}
MONGO_URIS={"mongodb://localhost:57017","mongodb://127.0.0.1:57017"}

def validate_destinations(pg_uri,mongo_uri):
    if pg_uri not in PG_URIS or mongo_uri not in MONGO_URIS:
        raise ValueError("Demo snapshot storage is restricted to the dedicated loopback databases.")

class Store:
    def __init__(self,pg_uri,mongo_uri):
        validate_destinations(pg_uri,mongo_uri)
        self.pg=psycopg.connect(pg_uri, client_encoding="UTF8",connect_timeout=4)
        try:
            actual_dir=self.pg.execute("SHOW data_directory").fetchone()[0]
            if Path(actual_dir).resolve()!=(ROOT/".local-db/pg").resolve():
                raise ValueError("Refusing PostgreSQL instance not owned by this project.")
            self.pg.commit()
            with self.pg.transaction():self.pg.execute(SCHEMA)
        except Exception:
            self.pg.close();raise
        self.mongo=MongoClient(mongo_uri,serverSelectionTimeoutMS=2500,socketTimeoutMS=4000)
        self.logs=self.mongo.shramii_demo.agent_logs
        self.history=self.mongo.shramii_demo.agent_event_history
    def verify_mongo(self):
        # Only the dedicated project-owned instance is eligible for writes.
        info=self.mongo.admin.command("getCmdLineOpts")
        actual=info.get("parsed",{}).get("storage",{}).get("dbPath")
        if not actual or Path(actual).resolve()!=(ROOT/".local-db/mongo").resolve():
            raise ValueError("Refusing MongoDB instance not owned by this project.")
    def snapshot(self,state,calls=None):
        # Serial replacement of an isolated synthetic schedule, not production booking mutation.
        calls=[dict(c,run_id=c.get("run_id") or str(uuid4())) for c in (calls or [state])]
        callers={next(v["customer_id"] for v in state["visits"] if v["id"]==c["visit_id"]) for c in calls if c.get("opt_out")}
        with self.pg.transaction():
            self.pg.execute("SELECT pg_advisory_xact_lock(20261228)")
            # A repeat of an already committed event must not roll back a newer schedule.
            existing=[]
            for call in calls:
                row=self.pg.execute("SELECT case_id,visit_id,choice,call_status,decision,reason FROM call_events WHERE event_id=%s",(call["run_id"],)).fetchone()
                if row:
                    expected=(call["case_id"],call["visit_id"],call.get("choice"),call["call_status"],call["decision"],call["reason"])
                    if row!=expected:raise ValueError("Event ID reused with different data.")
                    existing.append(call["run_id"])
            if existing and len(existing)!=len(calls):raise ValueError("Mixed new and repeated events; retry the original batch.")
            if not existing:
                # Refuse an accidental collision before replacing any rows.
                active=[(v["technician"],v["day"],v["slot"]) for v in state["visits"] if v["status"]!="cancelled"]
                if len(active)!=len(set(active)):raise ValueError("Duplicate active technician booking in proposed snapshot.")
                for table in ("call_responses","waiting_list","visits","customers","technicians"):
                    self.pg.execute("DELETE FROM "+table) # fixed allowlist; only verified demo cluster
                for t in TECHS:self.pg.execute("INSERT INTO technicians VALUES (%s)",(t,))
                ids={v["customer_id"] for v in state["visits"]}|{w["customer_id"] for w in state["waiting"]}
                for c in sorted(ids):self.pg.execute("INSERT INTO customers VALUES (%s,%s)",(c,c in callers))
                for v in state["visits"]:
                    self.pg.execute("INSERT INTO visits VALUES (%s,%s,%s,%s,%s,%s)",(v["id"],v["customer_id"],v["technician"],v["day"],v["slot"],v["status"]))
                for w in state["waiting"]:self.pg.execute("INSERT INTO waiting_list VALUES (%s,%s,%s)",(w["customer_id"],w["order"],w["ready"]))
                for call in calls:
                    fields=(call["case_id"],call["visit_id"],call.get("choice"),call["call_status"],call["decision"],call["reason"])
                    self.pg.execute("INSERT INTO call_responses VALUES (%s,%s,%s,%s,%s,%s)",fields)
                    event_id=call.get("run_id") or str(uuid4())
                    self.pg.execute("INSERT INTO call_events(event_id,case_id,visit_id,choice,call_status,decision,reason) VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(event_id) DO NOTHING",(event_id,*fields))
                    doc={k:call.get(k) for k in ("case_id","visit_id","choice","call_status","reply","details","decision","reason","human","events","answer","faq_id","opt_out","reviewer")}
                    doc["event_id"]=event_id
                    self.pg.execute("INSERT INTO audit_outbox(event_id,document) VALUES (%s,%s::jsonb) ON CONFLICT(event_id) DO NOTHING",(event_id,json.dumps(doc,ensure_ascii=False)))
        # Commit occurs before Mongo delivery; failure leaves a durable pending event.
        try:self.deliver_pending();return True
        except (PyMongoError,ValueError):return False
    def deliver_pending(self):
        self.verify_mongo()
        delivered=0
        with self.pg.transaction():
            for event_id,doc in self.pg.execute("SELECT event_id,document FROM audit_outbox WHERE NOT delivered ORDER BY created_at,event_id FOR UPDATE").fetchall():
                # Two idempotent views: per-run audit history and latest scenario view.
                # If the process crashes between Mongo and SQL, both upserts can be retried.
                self.history.update_one({"_id":str(event_id)},{"$setOnInsert":doc},upsert=True)
                self.logs.update_one({"_id":doc["case_id"]},{"$set":doc},upsert=True)
                self.pg.execute("UPDATE audit_outbox SET delivered=true WHERE event_id=%s",(event_id,))
                delivered+=1
        return delivered
    def pending_count(self):
        with self.pg.transaction():return self.pg.execute("SELECT count(*) FROM audit_outbox WHERE NOT delivered").fetchone()[0]
    def schedule(self):
        with self.pg.transaction():return self.pg.execute(SCHEDULE_SQL).fetchall()
    def human_cases(self):
        self.verify_mongo()
        return list(self.logs.find(HUMAN_QUERY,{"_id":1,"reason":1}).sort("_id",1))
    def close(self):
        self.pg.close();self.mongo.close()
