from collections import defaultdict
import re
from unicodedata import normalize


SERIAL = re.compile(r"[A-Z]{2}-[0-9]{3,7}")
EVIDENCE_KEY = re.compile(r"EV-[0-9]{3,8}")


def compact(value):
    if not isinstance(value, str) or len(value) > 160:
        raise ValueError("short print title or serial required")
    normalized = normalize("NFKC", value).strip().casefold()
    return " ".join(re.findall(r"[^\W_]+", normalized))


def identify(query, policy):
    raw = query.get("text", "")
    phrase = compact(raw)
    serial = normalize("NFKC", raw).strip().upper()
    serial = serial if SERIAL.fullmatch(serial) else None
    series = {key for key, labels in policy["terms"].items() if phrase in {compact(label) for label in labels}}
    return phrase, serial, series


def evidence_item(row, policy):
    for name in ("origin", "locator"):
        value = row.get(name)
        if not isinstance(value, str) or not 2 <= len(value.strip()) <= 100:
            raise ValueError("provenance source or locator is missing")
    if not isinstance(row.get("type"), str) or row["type"] not in policy["points"] or type(row.get("supports")) is not bool:
        raise ValueError("unrecognized evidence grade")
    return policy["points"][row["type"]] * (1 if row["supports"] else -1)


def rollup(print_record, records, policy):
    by_origin = defaultdict(list)
    invalid = 0
    for item in records:
        if item.get("kind") != "evidence" or item.get("active") is not True or item.get("edition") != print_record["id"]:
            continue
        if item.get("edition_rev") != print_record["revision"]:
            continue
        try:
            weight = evidence_item(item, policy)
        except ValueError:
            invalid += 1
            continue
        by_origin[item["origin"]].append((weight, item["id"], item))
    sources, mixed, total = [], [], 0
    for name, values in by_origin.items():
        # Duplicate publications of a single ledger never increase its vote.
        if len({value > 0 for value, _, _ in values}) > 1:
            mixed.append(name)
            continue
        weight, key, chosen = min(values, key=lambda row: (-abs(row[0]), row[1]))
        sources.append({"source": name, "id": key, "locator": chosen["locator"], "weight": weight})
        total += weight
    return total, sorted(sources, key=lambda row: (-abs(row["weight"]), row["id"])), sorted(mixed), invalid
