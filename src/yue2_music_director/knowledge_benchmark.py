"""Local reproducible retrieval diagnostic. No provider, Studio or write operations."""
import json
from pathlib import Path
import sqlite3
from contextlib import closing
from collections import defaultdict

SCHEMA = "historical-retrieval-benchmark-v1"
GROUPS = {"identity", "lexical", "paraphrase", "negative", "exploratory"}


def evaluate(database, fixture, *, retriever=None):
    from . import knowledge_bank as kb
    retrieve = kb.retrieve if retriever is None else retriever
    spec = json.loads(Path(fixture).read_text(encoding="utf-8"))
    if spec.get("schema") != SCHEMA:
        raise ValueError("Unknown retrieval benchmark")
    expected = {row["id"]: row["assets"] for row in spec["corpus"]}
    if len(expected) != len(spec["corpus"]):
        raise ValueError("Duplicate benchmark corpus ID")
    uri = Path(database).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        if db.execute("SELECT schema FROM meta").fetchone() != (kb.SCHEMA,):
            raise ValueError("Unsupported benchmark index")
        actual = {}
        for work_id, raw in db.execute("SELECT id, metadata FROM works"):
            meta = json.loads(raw)
            if meta["source_revision"] != kb.SOURCE_REV:
                raise ValueError("Benchmark source revision differs")
            actual[work_id] = {k:v["git_blob_sha"] for k,v in meta["assets"].items()}
    if actual != expected:
        raise ValueError("Benchmark v1 requires the exact twelve-work bundled corpus; rebuild from this checkout")
    rows, seen = [], set()
    totals = defaultdict(list)
    for case in spec["cases"]:
        if (case["id"] in seen or case["group"] not in GROUPS
                or not isinstance(case["relevant_ids"], list)
                or not set(case["relevant_ids"]) <= expected.keys()):
            raise ValueError("Invalid benchmark case")
        seen.add(case["id"])
        group = case["group"]
        if bool(case["relevant_ids"]) != (group in ("identity", "lexical", "paraphrase")):
            raise ValueError("Inconsistent benchmark relevance labels")
        hits = retrieve(database, case["query"], case["role"], limit=3)
        ids = [h["work"]["work_id"] for h in hits]
        ranks = [i for i, key in enumerate(ids,1) if key in case["relevant_ids"]]
        success = (bool(ranks) if group in ("identity","lexical","paraphrase")
                   else not ids if group == "negative" else None)
        rr = (1 / ranks[0] if ranks else 0.0) if case["relevant_ids"] else None
        rows.append({"id":case["id"], "role":case["role"], "group":group,
                     "query":case["query"], "expected_ids":case["relevant_ids"],
                     "retrieved_ids":ids, "success":success, "reciprocal_rank":rr,
                     "rationale":case["rationale"]})
        totals[group].append(rows[-1])
    summary = {}
    for group, items in sorted(totals.items()):
        scored = [x for x in items if x["success"] is not None]
        ranks = [x["reciprocal_rank"] for x in items if x["reciprocal_rank"] is not None]
        summary[group] = {"cases":len(items), "scored":len(scored),
                          "successes":sum(x["success"] for x in scored),
                          "success_rate":round(sum(x["success"] for x in scored)/len(scored),4) if scored else None,
                          "mrr_at_3":round(sum(ranks)/len(ranks),4) if ranks else None}
    return {"schema":SCHEMA, "corpus_works":len(actual), "top_k":3, "summary":summary,
            "cases":rows, "provider_calls":0, "studio_calls":0,
            "artistic_acceptance":False,
            "limits":"Developer-authored labels for a tiny historical corpus; not exhaustive, not independent human evaluation. Identity and lexical checks are separate from paraphrase; exploratory technique probes are unscored."}


def compare(database, fixture, probes):
    """Measure both policies with unchanged baseline and additional development probes."""
    from . import concept_retrieval as cr
    return {"schema":"historical-concept-comparison-v1", "candidate":cr.VERSION,
            "baseline":evaluate(database,fixture),
            "concept":evaluate(database,fixture,retriever=cr.retrieve),
            "additional_baseline":evaluate(database,probes),
            "additional_concept":evaluate(database,probes,retriever=cr.retrieve),
            "artistic_acceptance":False, "production_policy_changed":False,
            "limits":"Both fixtures are developer-labeled and visible during development; not independent held-out validation."}
