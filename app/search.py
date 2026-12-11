from collections import OrderedDict
import json
import threading

from app.domain.contracts import DEMOS
from app.domain.engine import evaluate
from app.errors import BusinessError, Missing
from app.jsoncodec import dump, object_value
from app.policies import get
from app.postings import lookup
from app.releases import active, checked_snapshot

# Counter queries repeat, and a result is fully determined by the published
# snapshot, its policy revision and the query.  Completed evaluations are
# reused while those stay unchanged; any new release lands under a different
# key.  The snapshot checksum is re-verified on every read before the cache is
# consulted, so a diverged storage still fails loudly.
_RESULT_CACHE = OrderedDict()
_RESULT_CACHE_LIMIT = 128
_RESULT_CACHE_LOCK = threading.Lock()


def context_for(actor, current, query):
    context = {"actor": actor.name, "role": actor.role,
               "revision": current["revision"], "generation": current["generation"]}
    if "minute" in query:
        context["minute"] = query["minute"]
    return context


def execute(query, rows, policy, context):
    query = object_value(query, "query")
    if sum(len(str(key)) for key in query) > 1500 or len(dump(query).encode("utf-8")) > 16000:
        raise BusinessError("Query exceeds its size limit")
    try:
        result = object_value(evaluate(query, rows, policy, context), "result")
        items = result.get("items")
        if not isinstance(items, list) or any(not isinstance(item, dict) or
             not isinstance(item.get("id"), str) or not item["id"] for item in items):
            raise BusinessError("Invalid item list returned by search")
        dump(result)
    except (ValueError, TypeError, KeyError, OverflowError) as error:
        raise BusinessError(str(error)[:300]) from error
    return result


def live_search(db, query, actor):
    query = object_value(query, "query")
    current = active(db)
    if current is None:
        raise Missing("Publish a catalog before searching")
    rows = checked_snapshot(db, current)
    key = (current["checksum"], current["revision"], dump(query))
    with _RESULT_CACHE_LOCK:
        cached = _RESULT_CACHE.get(key)
        if cached is not None:
            _RESULT_CACHE.move_to_end(key)
    if cached is None:
        policy = get(db, current["revision"])
        context = context_for(actor, current, query)
        label = query.get("text", "") or ""
        if isinstance(label, str):
            context["lexical_ids"] = lookup(db, current["generation"], label)
        result = execute(query, [body for _, _, body in rows], policy, context)
        cached = dump(result)
        with _RESULT_CACHE_LOCK:
            if key not in _RESULT_CACHE:
                _RESULT_CACHE[key] = cached
                _RESULT_CACHE.move_to_end(key)
                while len(_RESULT_CACHE) > _RESULT_CACHE_LIMIT:
                    _RESULT_CACHE.popitem(last=False)
    return {**json.loads(cached), "generation": current["generation"], "revision": current["revision"],
            "snapshot": current["checksum"]}


def validate_examples(rows, policy, actor, examples=None, current=None):
    current = current or {"revision": 0, "generation": 0}
    cases = examples if examples is not None else DEMOS
    if not isinstance(cases, (list, tuple)) or not 1 <= len(cases) <= 100:
        raise BusinessError("Supply 1–100 query examples")
    output = []
    for case in cases:
        if not isinstance(case, (list, tuple)) or len(case) != 2:
            raise BusinessError("Each example is [query, expected_top_id]")
        query, expected = case
        query = object_value(query, "example query")
        if expected is not None and not isinstance(expected, str):
            raise BusinessError("Expected item ID must be a string or null")
        result = execute(query, rows, policy, context_for(actor, current, query))
        actual = result["items"][0]["id"] if result["items"] else None
        output.append({"expected": expected, "actual": actual, "pass": actual == expected})
    return {"matched": sum(row["pass"] for row in output), "total": len(output), "cases": output}
