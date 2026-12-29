"""Integration checks against the isolated local services; no external databases."""
from pathlib import Path
import json
import psycopg
from src.fixtures import SUCCESS
from src.main import run_case
from src.store import Store
PG="postgresql://127.0.0.1:55432/shramii_demo"
MONGO="mongodb://127.0.0.1:57017"
def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument("phase",choices=["normal","outage","recover"]);a=p.parse_args()
    s=Store(PG,MONGO)
    path=Path("artifacts/db-hardening-checks.json")
    report=json.loads(path.read_text()) if path.exists() else {}
    try:
        if a.phase=="normal":
            r=run_case(SUCCESS);assert s.snapshot(r)
            first_count=s.pg.execute("SELECT count(*) FROM call_events").fetchone()[0];s.pg.commit()
            # Retrying identical delivery never duplicates the immutable event.
            assert s.snapshot(r)
            assert s.pg.execute("SELECT count(*) FROM call_events").fetchone()[0]==first_count;s.pg.commit()
            assert s.history.count_documents({"_id":r["run_id"]})==1
            try:
                with s.pg.transaction():
                    s.pg.execute("INSERT INTO visits SELECT 'collision',customer_id,technician,visit_day,slot,'booked' FROM visits WHERE status <> 'cancelled' LIMIT 1")
                raise AssertionError("duplicate accepted")
            except psycopg.errors.UniqueViolation:pass
            # Replaying an old event cannot roll back a newer synthetic schedule.
            latest=run_case(("newer_call","V02","1","Problem: leaking; landmark: Red Gate; time: 09:00","confirmed"))
            assert s.snapshot(latest)
            before=s.schedule()
            assert s.snapshot(r) and s.schedule()==before
            report.update(normal_store="pass",duplicate_slot="rejected",same_event_replay="one SQL + Mongo event",old_event_replay_preserves_newer_state="pass",audit_count=first_count)
            print("Actual DB: committed schedule, audit event, Mongo receipt, duplicate rejected.")
        elif a.phase=="outage":
            r=run_case(("outage_probe","V01","2","","cancelled"))
            assert not s.snapshot(r)
            assert s.pending_count()>=1
            assert s.pg.execute("SELECT count(*) FROM call_events WHERE event_id=%s",(r["run_id"],)).fetchone()[0]==1
            s.pg.commit()
            assert any(row[2]=="WL-W01" for row in s.schedule())
            report.update(outage_sql_commit="pass",outage_event_pending="pass",outage_event_id=r["run_id"])
            print("Mongo stopped: PostgreSQL schedule committed and outbox pending.")
        else:
            event_id=report["outage_event_id"]
            count=s.deliver_pending()
            assert count>=1 and s.pending_count()==0
            assert s.history.count_documents({"_id":event_id})==1
            assert s.deliver_pending()==0
            report.update(recovery="pass",recovered_events=count,replay_after_recovery="0 additional events")
            print("Mongo restarted: pending event delivered once; replay creates no duplicate.")
        path.write_text(json.dumps(report,indent=2))
    finally:s.close()
if __name__=="__main__":main()
