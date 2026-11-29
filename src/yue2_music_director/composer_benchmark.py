"""Frozen synthetic diagnostic cases; no artistry, generation or reference conversion."""
import hashlib
import json
import math
from pathlib import Path

from .intent_rubric import evaluate, validate

LABELS=("met","not_met","unknown")
SCHEMA="composer-intent-benchmark-v1"


def _same(expected, observed):
    if expected is None or observed is None:
        return expected is observed
    return (type(expected) in (int,float) and type(observed) in (int,float)
            and math.isclose(expected,observed,rel_tol=1e-9,abs_tol=1e-9))


def summarize(rows):
    matrix={a:{b:0 for b in LABELS} for a in LABELS}
    for row in rows:
        matrix[row["expected"]["status"]][row["actual"]["status"]]+=1
    return {"cases":len(rows),"matched":sum(row["match"] for row in rows),
            "status_matrix_expected_by_actual":matrix,
            "false_positive":matrix["not_met"]["met"],
            "false_negative":matrix["met"]["not_met"],
            "unexpected_abstention":matrix["met"]["unknown"]+matrix["not_met"]["unknown"],
            "unsupported_assertion":matrix["unknown"]["met"]+matrix["unknown"]["not_met"],
            "correct_abstention":matrix["unknown"]["unknown"],
            "numeric_mismatches":sum(not row["observed_match"] for row in rows),
            "report_status_mismatches":sum(not row["report_status_match"] for row in rows)}


def run(fixture_path):
    path=Path(fixture_path)
    if path.stat().st_size>1_000_000:
        raise ValueError("Benchmark fixture exceeds size limit")
    raw=path.read_bytes()
    fixture=json.loads(raw.decode("utf-8"))
    if (not isinstance(fixture,dict) or set(fixture)!={"schema","provenance","unavailable_reference_scores","cases"}
            or fixture["schema"]!=SCHEMA or not isinstance(fixture["cases"],list)
            or not 1<=len(fixture["cases"])<=128
            or not isinstance(fixture["provenance"],dict)
            or not isinstance(fixture["unavailable_reference_scores"],list)):
        raise ValueError("Invalid benchmark fixture")
    ids=set()
    rows=[]
    for case in fixture["cases"]:
        required={"id","category","abc","lyrics","rubric","expected","rationale"}
        if (not isinstance(case,dict) or not required<=set(case)<=required|{"max_seconds"}
                or not all(isinstance(case[k],str) and case[k].strip() for k in ("id","category","abc","lyrics","rationale"))
                or case["id"] in ids or len(case["abc"])>20000 or len(case["lyrics"])>10000):
            raise ValueError("Invalid or duplicate benchmark case")
        ids.add(case["id"])
        expect=case["expected"]
        if (not isinstance(expect,dict) or not {"status","observed"}<=set(expect)<={"status","observed","report_status"}
                or expect["status"] not in LABELS or
                (expect["status"]=="unknown")!=(expect["observed"] is None)
                or (expect["observed"] is not None and
                    (type(expect["observed"]) not in (float,int) or not math.isfinite(expect["observed"])))):
            raise ValueError("Invalid expected label")
        rubric=validate(case["rubric"])
        if len(rubric["items"])!=1 or rubric["items"][0]["id"]!=case["id"]:
            raise ValueError("Expected one matching rubric item per case")
        result=evaluate(case["abc"],case["lyrics"],rubric,max_seconds=case.get("max_seconds"))
        item=result["items"][0]
        actual={"status":item["status"],"observed":item["observed"],
                "report_status":result["status"],"reason":item["reason"],
                "evidence_path":item["evidence_path"]}
        observed_match=_same(expect["observed"],actual["observed"])
        report_match="report_status" not in expect or expect["report_status"]==actual["report_status"]
        rows.append({"id":case["id"],"category":case["category"],"rationale":case["rationale"],
                     "score_sha256":result["score_sha256"],"rubric_sha256":result["rubric_sha256"],
                     "expected":expect,"actual":actual,"observed_match":observed_match,
                     "report_status_match":report_match,
                     "match":expect["status"]==actual["status"] and observed_match and report_match})
    categories=sorted({row["category"] for row in rows})
    return {"schema":"composer-intent-benchmark-report-v1","fixture_sha256":hashlib.sha256(raw).hexdigest(),
            "provenance":fixture["provenance"],"summary":summarize(rows),
            "by_category":{c:summarize([r for r in rows if r["category"]==c]) for c in categories},
            "cases":rows,"unavailable_reference_scores":fixture["unavailable_reference_scores"],
            "real_score_cases":0,"provider_calls":0,"studio_calls":0,"artistic_acceptance":False}
