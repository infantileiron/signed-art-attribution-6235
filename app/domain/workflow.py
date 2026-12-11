from .attribution import EVIDENCE_KEY, evidence_item
from .citations import (is_page_record, normalize_volume, read_citation, with_page)


# Commands that record a re-mount/refiling of a volume's pages.  The first name
# is canonical; the rest are accepted aliases so a page-change slip can be
# submitted under the wording used on the desk.
PAGE_CHANGE_COMMANDS = (
    "refile_page",
    "change_page",
    "move_page",
    "remount_volume",
    "update_shoot_page",
    "page_change",
    "relocate_page",
    "更页",
)
PAGE_CHANGE_ALIASES = frozenset(PAGE_CHANGE_COMMANDS)


def _first(payload, names, default=None):
    for name in names:
        if name in payload and payload[name] is not None:
            return payload[name]
    return default


def _integer(value, name, low=1, high=9999):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{name} must be an integer from {low} through {high}")
    return value


def _page_change(payload, records, context):
    """Return the changes that move one volume's registered pages to a new page.

    Only the volume's own registered page records are rewritten; archived
    transcription slips keep their historic page.  Both the inscription record
    and the seal record moved together in a re-mount, so every registered page
    record of the volume follows unless the slip names particular records.
    """
    edition_id = _first(payload, ("edition", "edition_id", "print", "edition_no_id"))
    edition = next((row for row in records if row.get("kind") == "edition"
                    and row.get("id") == edition_id), None)
    if edition is None:
        raise ValueError("unknown edition")
    expected = _first(payload, ("edition_revision", "edition_rev", "revision"))
    if isinstance(expected, bool) or not isinstance(expected, int) or expected != edition["revision"]:
        raise ValueError("edition changed during review")
    volume = _first(payload, ("volume", "volume_id", "call_number", "shelfmark",
                              "ledger_no", "book", "册号", "底册号"))
    if not isinstance(volume, str) or not volume.strip():
        raise ValueError("attach the volume whose page is being changed")
    new_page = _integer(_first(payload, ("page", "new_page", "shoot_page", "页码", "新页码")),
                        "page")
    wanted = _first(payload, ("records", "record_ids", "page_records", "原页记录"))
    if wanted is not None and (not isinstance(wanted, list)
                               or any(not isinstance(key, str) for key in wanted)):
        raise ValueError("records must be a list of record IDs")

    key = normalize_volume(volume)
    targets = []
    for record in records:
        if record.get("kind") != "evidence" or record.get("active") is not True:
            continue
        if record.get("edition") != edition["id"] or record.get("edition_rev") != edition["revision"]:
            continue
        if not is_page_record(record):
            continue
        citation = read_citation(record)
        if citation is None or normalize_volume(citation["volume"]) != key:
            continue
        targets.append((record, citation))
    if not targets:
        raise ValueError("volume has no registered page record to change")
    if wanted is not None:
        selected = set(wanted)
        targets = [(record, citation) for record, citation in targets
                   if record.get("id") in selected]
        if not targets:
            raise ValueError("records do not belong to this volume's registered pages")

    # A page change already recorded is a no-op even under a fresh retry key,
    # so replaying the same slip cannot add another catalogue version.
    targets = [(record, citation) for record, citation in targets
               if citation["page"] != new_page]

    reason = payload.get("reason")
    if reason is not None and (not isinstance(reason, str) or not 8 <= len(reason.strip()) <= 200):
        raise ValueError("attach a collection rationale")
    changes = []
    for record, citation in targets:
        old_page = citation["page"]
        row = {**record,
               "page": new_page,
               "locator": with_page(record.get("locator"), new_page),
               "revision": record["revision"] + 1,
               "previous_page": old_page}
        row.setdefault("volume", citation["volume"])
        if reason is not None:
            row["intake_note"] = reason.strip()
        row["review_generation"] = context["generation"] + 1
        changes.append(row)
    return {
        "changes": changes,
        "response": {"edition": edition["id"], "volume": volume.strip(),
                     "page": new_page, "changed": [row["id"] for row in changes],
                     "already_filed": not changes},
    }


def apply(command, payload, records, policy, context):
    if context["role"] != "publisher":
        raise ValueError("provenance publisher required")
    if command in PAGE_CHANGE_ALIASES:
        return _page_change(payload, records, context)
    if command not in {"dispute_provenance", "add_provenance_evidence"}:
        raise ValueError("unknown provenance operation")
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
