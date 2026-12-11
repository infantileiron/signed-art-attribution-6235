from .attribution import EVIDENCE_KEY, evidence_item


def apply(command, payload, records, policy, context):
    if command not in {"dispute_provenance", "add_provenance_evidence"} or context["role"] != "publisher":
        raise ValueError("provenance publisher required")
    edition = next((row for row in records if row["id"] == payload.get("edition") and row.get("kind") == "edition"), None)
    expected = payload.get("edition_revision")
    if edition is None or type(expected) is not int or expected != edition["revision"]:
        raise ValueError("edition changed during review")
    key = payload.get("id")
    if not isinstance(key, str) or not EVIDENCE_KEY.fullmatch(key):
        raise ValueError("invalid provenance ID")
    previous = next((row for row in records if row["id"] == key), None)
    reason = payload.get("reason")
    if not isinstance(reason, str) or not 8 <= len(reason.strip()) <= 200:
        raise ValueError("attach a collection rationale")
    if command == "dispute_provenance":
        if (not previous or previous.get("kind") != "evidence" or previous.get("edition") != edition["id"]
                or previous.get("edition_rev") != expected or previous.get("active") is not True):
            raise ValueError("only evidence in the current edition can be disputed")
        row = {**previous, "active": False, "revision": previous["revision"] + 1}
    else:
        if previous:
            raise ValueError("evidence ID was already used")
        row = {"id": key, "kind": "evidence", "active": True, "edition": edition["id"], "edition_rev": expected, "revision": 1}
        row.update({name: payload.get(name) for name in ("origin", "locator", "type", "supports")})
        evidence_item(row, policy)
    row["intake_note"] = reason.strip()
    row["review_generation"] = context["generation"] + 1
    return {"changes": [row], "response": {"id": key, "active": row["active"], "edition": edition["id"]}}
