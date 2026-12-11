"""Ledger citations and the single shoot slot reserved per volume.

A citation is the ``origin`` + ``locator`` pair carried by an evidence record;
the locator reads ``<volume>-<page>`` (for example ``NL7-19``).  One physical
volume may be cited by many records:

* its registered page records, and
* transcription slips (抄签) copied from it, whose Latin volume number is
  often transcribed in a different case (``NL7``, ``nl7``, ``Nl7``).

Every spelling names the same volume, so a volume occupies exactly one shoot
slot.  Volumes known only from slips still get a slot, because the copied book
itself exists; they are marked ``physical: false`` only because no registered
page record was supplied.

Only one page is photographed per volume.  The page decision prefers evidence
that cannot be recovered from any other page: a recognisable original seal
outranks a complete inscription, because the seal is what tells a later
re-engraving from the first printing.  A complete inscription only settles a
tie between pages whose seal evidence is equal.  In the North Library volume
this selects page 19: its half inscription still names the print and its
chipped original seal is the only record of the re-engraving, while page 12's
complete inscription can be set from the catalogue text even though its seal
is worn away and cannot be photographed at all.
"""

from collections import defaultdict
from functools import lru_cache
from unicodedata import normalize
import re


# ``<volume><separator><page>``; the optional ``p.``/``页`` covers citations
# such as ``NL7 p.19``.  The page is the last 1-4 digits of the locator.
LOCATOR = re.compile(
    r"^(?P<volume>.+?)\s*(?:[-–—:;/#_.]\s*|\s+)"
    r"(?:p(?:age)?\.?\s*)?(?P<page>[0-9]{1,4})\s*(?:页)?$",
    re.IGNORECASE,
)

ORIGIN_KEYS = ("origin", "source", "holding", "institution", "馆藏", "馆名")
LOCATOR_KEYS = ("locator", "citation", "citation_text", "call_number", "shelfmark", "引文", "出处")
VOLUME_KEYS = ("volume", "volume_id", "volume_no", "call_number", "shelfmark",
               "ledger_no", "book", "册号", "底册号")
PAGE_KEYS = ("page", "page_no", "folio", "页码", "页")

SLIP_ROLES = frozenset({
    "slip", "copy", "transcription", "transcription_slip", "transcription_copy",
    "copy_slip", "catalog_copy", "抄签", "抄本", "转录", "目录抄件",
})
PAGE_ROLES = frozenset({
    "volume_page", "page", "registered_page", "registered", "physical", "original",
    "plate_register", "原页", "登记页",
})
# Known evidence grades that are citations but not the volume's registered page
# record; a page change rewrites only the registered page records.
NON_PAGE_TYPES = frozenset({
    "edition_voucher", "catalog_copy", "later_mark", "letter", "invoice", "receipt",
    "voucher", "copy", "slip", "抄签", "抄本", "目录抄件"})
PAGE_TYPES = frozenset({
    "plate_register", "volume_page", "registered_page", "page", "原页", "登记页"})

SEAL_KEYS = ("seal", "seal_state", "seal_condition", "seal_status", "seal_impression",
             "stamp", "stamp_state", "stamp_condition", "印章", "印")
INSCRIPTION_KEYS = ("inscription", "inscription_state", "inscription_completeness",
                    "inscription_status", "title_inscription", "colophon",
                    "inscription_text", "题款", "款识")
NOTE_KEYS = ("note", "notes", "description", "condition", "condition_note", "remark",
             "remarks", "memo", "备注", "说明")

SEAL_ORIGINAL_FLAGS = ("original_seal", "seal_original", "seal_legible", "seal_intact",
                       "seal_chipped", "seal_present", "seal_visible", "seal_readable",
                       "has_original_seal", "original_seal_present")
SEAL_WORN_FLAGS = ("seal_worn", "seal_missing", "seal_lost", "seal_effaced", "seal_rubbed")
INSCRIPTION_COMPLETE_FLAGS = ("inscription_complete", "inscription_full", "full_inscription",
                              "has_full_inscription", "complete_inscription")
INSCRIPTION_PARTIAL_FLAGS = ("inscription_partial", "partial_inscription", "half_inscription")

SEAL_ORIGINAL = ("original", "chipped", "intact", "legible", "recognisable", "recognizable",
                 "sharp", "survives", "present", "recognized", "recognised",
                 "原印", "缺角", "完印", "可辨", "能辨认", "辨认", "存印", "原钤")
SEAL_WORN = ("worn", "lost", "missing", "effaced", "rubbed", "abraded", "illegible",
             "gone", "磨", "磨损", "磨掉", "无印", "失印", "不清")
INSCRIPTION_COMPLETE = ("complete", "full", "intact", "entire", "whole", "齐全", "完整")
INSCRIPTION_PARTIAL = ("half", "partial", "fragment", "fragmentary", "broken",
                       "剩", "半", "残缺", "不全", "残")

# A registered page record always wins over a slip: slips are archived copies
# and must not keep a superseded page alive.
PHYSICAL_BONUS = 1000

# Order in which page evidence is weighed.  The first entry is what the card
# must preserve at all costs; later entries only settle a tie.
DEFAULT_PRIORITY = ("seal", "inscription")


@lru_cache(maxsize=8192)
def normalize_id(value):
    """Fold width, case and whitespace.  Latin volume numbers ignore case."""
    return " ".join(normalize("NFKC", value).strip().casefold().split())


VOLUME_SPACE = re.compile(r"\s+")


def normalize_volume(value):
    """Canonical text of a volume call number for shoot-slot comparison.

    Case and width are folded, because a Latin volume number is explicitly
    case-insensitive (``NORTHLD7``, ``northld7`` and ``NoRtHlD7`` are one
    ledger), and spacing is dropped so ``NL 7`` matches ``NL7``.  Separator
    punctuation is preserved: ``NL-7`` is not silently merged with ``NL7``,
    because merging two genuinely different call numbers would hide a book
    that needs its own photograph.
    """
    return VOLUME_SPACE.sub("", normalize_id(value))


def parse_locator(locator):
    """Split a locator into ``(volume, page)``; page is ``None`` when absent."""
    if not isinstance(locator, str):
        return None, None
    text = normalize("NFKC", locator).strip()
    if not text:
        return None, None
    match = LOCATOR.match(text)
    if match is None:
        return text, None
    volume = match.group("volume").strip()
    if not volume:
        return text, None
    return volume, int(match.group("page"))


def with_page(locator, page):
    """Return ``locator`` with its trailing page replaced by ``page``."""
    text = normalize("NFKC", locator).strip() if isinstance(locator, str) else ""
    _, current = parse_locator(text)
    if current is None:
        return f"{text}-{page}" if text else str(page)
    return re.sub(r"[0-9]{1,4}(\s*页)?\s*$", str(page), text, count=1)


def _first_text(record, names):
    for name in names:
        value = record.get(name)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _text(value):
    return normalize("NFKC", value).casefold() if isinstance(value, str) else ""


def _nested(record):
    for name in ("condition", "condition_note", "physical_condition"):
        value = record.get(name)
        if isinstance(value, dict):
            yield value
        elif isinstance(value, str):
            yield {"note": value}


def _field_text(record, names):
    for source in (record, *_nested(record)):
        for name in names:
            value = source.get(name)
            if isinstance(value, str) and value.strip():
                return _text(value)
    return ""


def _note_text(record):
    parts = []
    for source in (record, *_nested(record)):
        for name in NOTE_KEYS:
            value = source.get(name)
            if isinstance(value, str):
                parts.append(_text(value))
    return " ".join(parts)


def _seal_score(record):
    for flag in SEAL_ORIGINAL_FLAGS:
        if record.get(flag) is True:
            return 40
    for flag in SEAL_WORN_FLAGS:
        if record.get(flag) is True:
            return 0
    text = _field_text(record, SEAL_KEYS)
    if text:
        # A worn note wins even if it mentions the original seal: "原印磨掉"
        # still describes a seal that cannot be photographed.
        if any(token in text for token in SEAL_WORN):
            return 0
        if any(token in text for token in SEAL_ORIGINAL):
            return 40
        return 10
    note = _note_text(record)
    if any(token in note for token in SEAL_WORN):
        return 0
    if any(token in note for token in SEAL_ORIGINAL):
        return 40
    return 0


def _inscription_score(record):
    for flag in INSCRIPTION_COMPLETE_FLAGS:
        if record.get(flag) is True:
            return 20
    for flag in INSCRIPTION_PARTIAL_FLAGS:
        if record.get(flag) is True:
            return 5
    text = _field_text(record, INSCRIPTION_KEYS)
    if text:
        if any(token in text for token in INSCRIPTION_COMPLETE):
            return 20
        if any(token in text for token in INSCRIPTION_PARTIAL):
            return 5
        return 5
    note = _note_text(record)
    if any(token in note for token in INSCRIPTION_COMPLETE):
        return 20
    if any(token in note for token in INSCRIPTION_PARTIAL):
        return 5
    return 0


def _role(record):
    role = record.get("record_role")
    return normalize_id(role) if isinstance(role, str) else ""


SLIP_TOKENS = frozenset({"slip", "slips", "copy", "copies", "transcription", "抄签", "抄本", "转录"})


@lru_cache(maxsize=4096)
def _slip_origin(origin):
    """True when an origin name itself marks transcription copies."""
    tokens = set(re.split(r"[^0-9a-z㐀-鿿]+", normalize_id(origin)))
    return bool(tokens & SLIP_TOKENS)


def is_transcription(record):
    """True for a transcription slip (archived copy) rather than a page record."""
    if _role(record) in SLIP_ROLES:
        return True
    if isinstance(record.get("type"), str) and normalize_id(record["type"]) in SLIP_ROLES:
        return True
    if record.get("transcription") is True or record.get("is_copy") is True:
        return True
    if record.get("physical") is False or record.get("registered") is False:
        return True
    for name in ("copy_of", "transcribed_from", "copied_from", "source_record"):
        if isinstance(record.get(name), str) and record[name].strip():
            return True
    origin = record.get("origin")
    if isinstance(origin, str) and _slip_origin(origin):
        return True
    identifier = record.get("id")
    if isinstance(identifier, str) and re.match(r"(?:SLIP|TS|COPY|CJ)[-_]", identifier, re.IGNORECASE):
        return True
    return False


def is_page_record(record):
    """True for a registered page of the physical volume.

    A page record is the volume's own register entry: it cites the volume and
    describes a physical page.  Vouchers, catalogue copies and transcription
    slips cite the volume too but are not its page register, so a re-mount must
    not rewrite them.
    """
    if is_transcription(record):
        return False
    if record.get("physical") is False or record.get("registered") is False:
        return False
    role = _role(record)
    if role in PAGE_ROLES:
        return True
    if record.get("physical") is True or record.get("registered") is True:
        return True
    kind = record.get("type")
    if isinstance(kind, str):
        normalized = normalize_id(kind)
        if normalized in PAGE_TYPES:
            return True
        if normalized in NON_PAGE_TYPES:
            return False
    return True


def read_citation(record):
    """Return ``{"origin", "volume", "page", "locator"}`` or ``None``."""
    if record.get("kind") != "evidence" or record.get("active") is not True:
        return None
    origin = _first_text(record, ORIGIN_KEYS)
    if origin is None:
        return None
    locator = _first_text(record, LOCATOR_KEYS)
    explicit_volume = _first_text(record, VOLUME_KEYS)
    page = record.get("page")
    if type(page) is not int:
        raw_page = _first_text(record, PAGE_KEYS)
        page = int(raw_page) if raw_page is not None and raw_page.isascii() and raw_page.isdecimal() else None
    parsed_volume, parsed_page = parse_locator(locator)
    volume = explicit_volume or parsed_volume
    if page is None:
        page = parsed_page
    if not isinstance(volume, str) or not volume.strip():
        return None
    if isinstance(page, bool) or (page is not None and not 1 <= page <= 9999):
        page = None
    if not isinstance(locator, str) or not locator.strip():
        locator = f"{volume}-{page}" if page is not None else volume
    return {"origin": origin, "volume": volume.strip(), "page": page, "locator": locator.strip()}


def _priority(policy):
    order = policy.get("shoot_priority") if isinstance(policy, dict) else None
    if not isinstance(order, (list, tuple)) or not order:
        return DEFAULT_PRIORITY
    wanted = [str(name).strip().lower() for name in order if str(name).strip()]
    # Only the two known kinds of page evidence participate; unknown entries
    # are ignored rather than reordering the decision.
    filtered = [name for name in wanted if name in ("seal", "inscription")]
    return tuple(filtered) or DEFAULT_PRIORITY


def _rank(policy):
    """Compare page records: registered pages first, then evidence, then order.

    The first priority kind gets a much larger weight than the second, so the
    kind that cannot be recovered from any other page always decides; the
    secondary kind only breaks ties among pages with equal primary evidence.
    """
    order = _priority(policy)

    def key(item):
        record, citation = item
        scores = {"seal": _seal_score(record), "inscription": _inscription_score(record)}
        evidence = 0
        for position, kind in enumerate(order):
            weight = 100 if position == 0 else 1
            evidence += scores.get(kind, 0) * weight
        return (
            -(PHYSICAL_BONUS if is_page_record(record) else 0),
            -evidence,
            citation["page"] if citation["page"] is not None else 10 ** 9,
            str(record.get("id", "")),
        )
    return key


def _basis(record, policy=None):
    order = _priority(policy or {})
    scores = {"seal": _seal_score(record), "inscription": _inscription_score(record)}
    present = [kind for kind in order if scores.get(kind)]
    if len(present) > 1:
        return "+".join(present)
    if present:
        return present[0]
    return "page_order"


def _evidence_index(records):
    index = defaultdict(list)
    for record in records:
        if record.get("kind") == "evidence" and record.get("active") is True:
            index[record.get("edition")].append(record)
    return index


def citations_for_edition(edition, records, evidence_index=None, policy=None):
    """One citation (one page) per physical volume cited by ``edition``."""
    edition_id, revision = edition.get("id"), edition.get("revision")
    scoped = (evidence_index if evidence_index is not None else _evidence_index(records)).get(edition_id, ())
    rank = _rank(policy or {})
    groups = defaultdict(list)
    for record in scoped:
        if record.get("edition_rev") != revision:
            continue
        citation = read_citation(record)
        if citation is None:
            continue
        # The volume number identifies the shoot slot; slips copied from the
        # same book attach to it even when filed under another origin.
        groups[normalize_volume(citation["volume"])].append((record, citation))
    output = []
    for volume_key, candidates in groups.items():
        pages = [(record, citation) for record, citation in candidates if is_page_record(record)]
        pool = pages or candidates
        chosen_record, chosen = min(pool, key=rank)
        page_numbers = sorted({citation["page"] for _, citation in pool if citation["page"] is not None})
        origins = sorted({_text(citation["origin"]) for _, citation in candidates})
        output.append({
            "source": chosen["origin"],
            "origin": chosen["origin"],
            "volume": chosen["volume"],
            "volume_key": volume_key,
            "page": chosen["page"],
            "shoot_page": chosen["page"],
            "locator": chosen["locator"],
            "physical": bool(pages),
            "basis": _basis(chosen_record, policy),
            "pages": page_numbers,
            "transcriptions": sum(1 for record, _ in candidates if is_transcription(record)),
            "registrations": len(pages),
            "records": len(candidates),
            "origins": origins[:8],
        })
    # Registered volumes first, then a stable order so the photographer's list
    # does not move between identical queries.
    output.sort(key=lambda row: (not row["physical"], normalize_id(row["origin"]), volume_key))
    return output


def citations_by_edition(records, policy=None):
    """Group citations once for every edition present in ``records``."""
    index = _evidence_index(records)
    return {(record.get("id"), record.get("revision")): citations_for_edition(record, records, index, policy)
            for record in records if record.get("kind") == "edition"}


def citation_page(edition, volume, records, policy=None):
    """The page to shoot for ``volume`` in ``edition`` (``None`` if uncited)."""
    key = normalize_volume(volume)
    for citation in citations_for_edition(edition, records, policy=policy):
        if citation["volume_key"] == key:
            return citation["page"]
    return None
