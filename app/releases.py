import json
from collections import OrderedDict
import threading

from app.errors import Conflict, Missing
from app.inventory import change_number, rows_at_head, snapshot_digest, snapshot_digest_raw
from app.jsoncodec import dump, integer, load
from app.policies import get
from app.postings import build

# Parsed snapshots are reused only after the stored bytes are re-hashed and
# matched against the release checksum on every read, so storage divergence is
# still caught immediately; the cache merely skips re-parsing bytes whose
# integrity was just proven.  Keyed by that checksum.
_PARSED_CACHE = OrderedDict()
_PARSED_CACHE_LIMIT = 4
_PARSED_CACHE_LOCK = threading.Lock()


def active(db):
    row = db.execute("SELECT releases.* FROM releases JOIN live USING(generation)").fetchone()
    return dict(row) if row else None


def require_generation(db, expected):
    integer(expected, "expected_generation")
    current = active(db)
    observed = current["generation"] if current else 0
    if observed != expected:
        raise Conflict("Publication changed", details={"generation": observed})
    return current


def get_release(db, generation):
    integer(generation, "generation", 1)
    row = db.execute("SELECT * FROM releases WHERE generation=?", (generation,)).fetchone()
    if row is None:
        raise Missing("Release does not exist")
    return dict(row)


def all_releases(db):
    return [dict(row) for row in db.execute("SELECT * FROM releases ORDER BY generation DESC LIMIT 100")]


def materialized(db, generation):
    return [(row["document_id"], row["sequence"], load(row["body"])) for row in db.execute(
        "SELECT * FROM release_documents WHERE generation=? ORDER BY document_id", (generation,))]


def checked_snapshot(db, release):
    rows = [(row["document_id"], row["sequence"], row["body"]) for row in db.execute(
        "SELECT document_id,sequence,body FROM release_documents WHERE generation=? ORDER BY document_id",
        (release["generation"],))]
    checksum = release["checksum"]
    if snapshot_digest_raw(rows) != checksum:
        raise Conflict("Published snapshot does not match its checksum")
    with _PARSED_CACHE_LOCK:
        cached = _PARSED_CACHE.get(checksum)
        if cached is not None:
            _PARSED_CACHE.move_to_end(checksum)
            return list(cached)
    # The checksum above already vouches for the stored bytes, which dump()
    # wrote canonically, so a plain parse cannot smuggle duplicate keys here.
    parsed = [(key, sequence, json.loads(raw)) for key, sequence, raw in rows]
    with _PARSED_CACHE_LOCK:
        if checksum not in _PARSED_CACHE:
            _PARSED_CACHE[checksum] = parsed
            _PARSED_CACHE.move_to_end(checksum)
            while len(_PARSED_CACHE) > _PARSED_CACHE_LIMIT:
                _PARSED_CACHE.popitem(last=False)
    return parsed


def publish(db, revision, expected, actor, reason="publish", target=None):
    previous = require_generation(db, expected)
    get(db, revision)
    if target is None:
        records = rows_at_head(db)
    else:
        template = checked_snapshot(db, get_release(db, target))
        current_by_id = {key: (seq, body) for key, seq, body in rows_at_head(db)}
        # A new value, ACL or withdrawal supersedes the historical value even during rollback.
        records = [(key, *current_by_id[key]) for key, _, _ in template if key in current_by_id]
    signature = snapshot_digest(records)
    high_water = change_number(db)
    if previous and reason == "publish" and all(
        previous[key] == value for key, value in
        (("checksum", signature), ("revision", revision), ("high_water", high_water))
    ):
        return previous
    generation = db.execute(
        "INSERT INTO releases(revision,parent,high_water,checksum,reason,actor) VALUES (?,?,?,?,?,?)",
        (revision, previous["generation"] if previous else None, high_water, signature, reason, actor)
    ).lastrowid
    db.executemany("INSERT INTO release_documents VALUES (?,?,?,?)",
                   [(generation, key, sequence, dump(body)) for key, sequence, body in records])
    build(db, generation, previous["generation"] if previous else None, records)
    db.execute("INSERT INTO live VALUES (1,?) ON CONFLICT(singleton) DO UPDATE SET generation=excluded.generation",
               (generation,))
    return get_release(db, generation)
