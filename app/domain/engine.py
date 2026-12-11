from collections import defaultdict

from .attribution import compact, identify, rollup
from .citations import citations_for_edition, normalize_volume


def _attach_pages(sources, citations):
    """Annotate each single-volume source with its chosen shoot page.

    ``sources`` stays one entry per cited origin (duplicate publications of one
    ledger still count once) and keeps its own winning evidence record.  When
    that origin cites exactly one volume, the page chosen for the shoot slot is
    added as ``shoot_page`` / ``shoot_locator`` so the photographer can read it
    straight off the citation.  An origin that cites several volumes gets no
    single page; the per-volume ``citations`` list carries those pages instead.
    """
    by_origin = defaultdict(list)
    for citation in citations:
        by_origin[citation["origin"].casefold()].append(citation)
    for source in sources:
        matches = by_origin.get(source["source"].casefold(), ())
        if len(matches) != 1:
            source["shoot_page"] = None
            source["shoot_locator"] = None
            continue
        citation = matches[0]
        source["volume"] = citation["volume"]
        source["shoot_page"] = citation["shoot_page"]
        source["shoot_locator"] = citation["locator"]
    return sources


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
    # Index evidence once so each matching edition rolls up and cites only its
    # own records; a volume's citations are likewise built once per edition.
    evidence_by_edition = defaultdict(list)
    for item in records:
        if item.get("kind") == "evidence" and item.get("active") is True:
            evidence_by_edition[item.get("edition")].append(item)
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
        weight, origins, mixed, malformed = rollup(row, evidence_by_edition.get(row["id"], ()), policy)
        level = 2 if weight >= policy["approval_min"] and sum(source["weight"] > 0 for source in origins) >= 2 else 0
        if level == 0 and weight >= policy["rank_floor"]:
            level = 1
        if level < requirements[floor]:
            continue
        name = ("unconfirmed", "plausible", "supported")[level]
        citations = citations_for_edition(row, records, evidence_by_edition, policy)
        result = {"id": row["id"], "title": row["title"], "serial": row["serial"], "language": language,
                  "attribution": name, "artist_claim": row["claimed_artist"],
                  "sources": _attach_pages(origins, citations),
                  "citations": citations, "shoot_citations": citations,
                  "mixed_origins": mixed, "quarantined": malformed, "revision": row["revision"]}
        ranked.append((-identity, -level, -weight, row["id"], result))
    return {"items": [entry[-1] for entry in sorted(ranked)[:15]], "status": "found" if ranked else "no_supported_attribution"}
