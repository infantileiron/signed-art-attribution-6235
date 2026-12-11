from .attribution import compact, identify, rollup


def evaluate(query, records, policy, context):
    language = query.get("lang", "en")
    floor = query.get("confidence", "any")
    if language not in policy["languages"] or floor not in ("any", "supported", "plausible"):
        raise ValueError("unknown lookup language or attribution filter")
    phrase, serial, series = identify(query, policy)
    if not phrase:
        return {"items": [], "status": "provide_title_or_number"}
    if len(series) > 1 and serial is None:
        return {"items": [], "status": "clarify_series"}
    requirements = {"any": 0, "plausible": 1, "supported": 2}
    ranked = []
    for row in records:
        if row.get("kind") != "edition" or row.get("state") != "cataloged":
            continue
        identity = 0
        if serial:
            identity = 3 if row.get("serial") == serial else 0
        elif row.get("series") in series:
            identity = 2
        elif isinstance(row.get("title"), str) and set(phrase.split()) <= set(compact(row["title"]).split()):
            identity = 1
        if not identity:
            continue
        weight, origins, mixed, malformed = rollup(row, records, policy)
        level = 2 if weight >= policy["approval_min"] and sum(source["weight"] > 0 for source in origins) >= 2 else 0
        if level == 0 and weight >= policy["rank_floor"]:
            level = 1
        if level < requirements[floor]:
            continue
        name = ("unconfirmed", "plausible", "supported")[level]
        result = {"id": row["id"], "title": row["title"], "serial": row["serial"], "language": language,
                  "attribution": name, "artist_claim": row["claimed_artist"], "sources": origins,
                  "mixed_origins": mixed, "quarantined": malformed, "revision": row["revision"]}
        ranked.append((-identity, -level, -weight, row["id"], result))
    return {"items": [entry[-1] for entry in sorted(ranked)[:15]], "status": "found" if ranked else "no_supported_attribution"}
