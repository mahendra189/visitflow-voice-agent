import argparse, json, os
from pathlib import Path
from uuid import uuid4
from time import perf_counter
from langsmith import tracing_context, Client
from .fixtures import seed, CASES, SUCCESS, BILINGUAL, BATCH
from .agents import build_graph

def run_case(case,model=None,trace=False,schedule=None,reviewer=False):
    name,visit,choice,reply,expected=case
    visits,waiting=seed() if schedule is None else schedule
    run_id=uuid4()
    # Explicit opt-in, never upload logs by default.
    start=perf_counter()
    with tracing_context(enabled=trace,project_name="shramii-mock-voice"):
        result=build_graph(model,reviewer=reviewer).invoke(dict(case_id=name,visit_id=visit,choice=choice,reply=reply,visits=visits,waiting=waiting,events=[]),config={"run_id":run_id,"run_name":name,"tags":["synthetic","success" if expected!="human" else "human-handoff"]})
    result["expected"]=expected;result["pass"]=expected is None or result["decision"]==expected
    result["run_id"]=str(run_id)
    result["duration_ms"]=round((perf_counter()-start)*1000,3)
    return result

def main():
    p=argparse.ArgumentParser(description="Mock repair-visit agent")
    p.add_argument("--case",default="all")
    p.add_argument("--interactive",action="store_true",help="Simulate a customer call using typed input")
    p.add_argument("--batch",action="store_true",help="Process all ten visits in one shared schedule")
    p.add_argument("--model",default=None,help="Optional local Ollama model")
    p.add_argument("--db",action="store_true",help="Persist to isolated local databases")
    p.add_argument("--reviewer",action="store_true",help="Optional advisory-only local System One review")
    p.add_argument("--trace",action="store_true",help="Upload SYNTHETIC traces to configured LangSmith project")
    p.add_argument("--output",default="artifacts/results.json")
    args=p.parse_args()
    if args.trace and not os.getenv("LANGSMITH_API_KEY"):p.error("--trace needs your LangSmith API key in the environment")
    cases=BATCH if args.batch else [*CASES,BILINGUAL,SUCCESS]
    if args.case!="all":cases=[c for c in cases if c[0]==args.case]
    if args.interactive:
        print("Press 1 to confirm tomorrow’s visit, 2 to cancel, 3 to reschedule (blank = no answer).")
        choice=input("Customer key: ").strip() or None
        reply=input("Appliance issue / landmark / preferred time (Hindi or English): ") if choice in {"1","3"} else ""
        cases=[("interactive","V01",choice,reply,None)]
    if not cases:p.error("unknown case")
    store=None
    if args.db:
        from .store import Store
        store=Store(os.getenv("SHRAMII_PG","postgresql://localhost:55432/shramii_demo"),os.getenv("SHRAMII_MONGO","mongodb://127.0.0.1:57017"))
    results=[]
    schedule=None
    try:
        for c in cases:
            result=run_case(c,args.model,args.trace,schedule,reviewer=args.reviewer)
            if args.batch:schedule=(result["visits"],result["waiting"])
            results.append(result)
            print(f"{c[0]:20} {result['decision']:12} {'PASS' if result['pass'] else 'FAIL'} | {result['reason']}")
            if store and not args.batch and not store.snapshot(result):print("MongoDB delivery pending in SQL outbox; schedule committed.")
        if store and args.batch and not store.snapshot(results[-1], calls=results):print("MongoDB delivery pending in SQL outbox; schedule committed.")
        if store:
            print("\nPostgres tomorrow's schedule (final schedule):")
            for row in store.schedule():print(" | ".join(map(str,row)))
            pending=store.pending_count()
            if pending:
                print(f"MongoDB unavailable; {pending} outbox event(s) pending. No evidence claimed delivered.")
                human_cases=None
            else:
                human_cases=store.human_cases()
                print("\nMongoDB human handoffs:",json.dumps(human_cases,ensure_ascii=False,default=str))
            Path("artifacts/database_demo.json").write_text(json.dumps({"schedule":store.schedule(),"human_cases":human_cases,"pending_outbox":pending},default=str,ensure_ascii=False,indent=2))
    finally:
        if store:store.close()
    Path(args.output).parent.mkdir(parents=True,exist_ok=True)
    Path(args.output).write_text(json.dumps(results,ensure_ascii=False,indent=2))
    if args.trace:
        # Cloud sharing is explicit, not automatic. Links can be copied in LangSmith UI.
        Client().flush()
        print("LangSmith run IDs:",[r["run_id"] for r in results],"(verify in project before sharing)")
    raise SystemExit(0 if all(r["pass"] for r in results) else 1)
if __name__=="__main__":main()
