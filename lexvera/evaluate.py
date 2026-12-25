import json, time
from .db import ROOT,section_rows
from .research import answer

def run(demo=False):
    name="demo_eval.json" if demo else "evaluation.json"
    cases=json.loads((ROOT/"data"/name).read_text())
    rows=section_rows(demo)
    present={f"{r['doc_key']}:{r['number']}" for r in rows}
    details=[]; total=0; correct=0; hits=0; expected_count=0; refusals=0; good_refusals=0; skipped=0
    started=time.perf_counter()
    for case in cases:
        expected=set(case["expected"])
        if not present or not expected.issubset(present):
            details.append({**case,"status":"not run — expected provision missing","passed":None,"actual":[]}); skipped+=1; continue
        result=answer(case["question"],demo)
        predicted={f"{e['doc_key']}:{e['number']}" for e in result["evidence"]}
        correct+=len(predicted&expected); total+=len(predicted)
        expected_count+=len(expected); hits+=len(predicted&expected)
        refusals+=result["status"]=="refused"; good_refusals+=not expected and result["status"]=="refused"
        passed=(expected==predicted and bool(expected)==(result["status"]=="answered"))
        details.append({**case,"status":result["status"],"passed":passed,"actual":sorted(predicted),"latency_ms":result["latency_ms"]})
    run_count=len(cases)-skipped; passed=sum(d["passed"] is True for d in details)
    return {"cases":len(cases),"run":run_count,"passed":passed,"skipped":skipped,"citation_precision":round(correct/total*100,1) if total else None,"citation_recall":round(hits/expected_count*100,1) if expected_count else None,"exact_case_accuracy":round(passed/run_count*100,1) if run_count else None,"refusal_rate":round(refusals/run_count*100,1) if run_count else None,"correct_refusals":good_refusals,"duration_ms":round((time.perf_counter()-started)*1000),"details":details,"demo":demo}
