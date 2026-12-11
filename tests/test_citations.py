import math
import threading
import time

from app.access import Actor
from app.domain.citations import citations_for_edition, normalize_volume, parse_locator, with_page
from app.errors import BusinessError, Conflict, Forbidden
from app.inventory import rows_at_head
from tests.support import CatalogCase, PUBLISHER, VIEWER

EDITION = {"kind": "edition", "revision": 1, "series": "moon-bridge",
           "claimed_artist": "kano-yori", "state": "cataloged",
           "id": "FC-081", "serial": "FC-081", "title": "North library plate", "edition_no": 81}
PAGE_12 = {"kind": "evidence", "active": True, "edition": "FC-081", "edition_rev": 1,
           "revision": 1, "id": "EV-9012", "origin": "north-library", "type": "plate_register",
           "locator": "NL7-12", "supports": True,
           "note": "题款齐全，印章磨掉"}
PAGE_19 = {"kind": "evidence", "active": True, "edition": "FC-081", "edition_rev": 1,
           "revision": 1, "id": "EV-9019", "origin": "north-library", "type": "plate_register",
           "locator": "NL7-19", "supports": True,
           "note": "只剩半行题款，缺角原印，能辨认翻刻"}
QUERY = {"text": "FC-081", "lang": "en", "confidence": "any"}


def slip(index, page=None, volume=None):
    """A transcription slip of the North Library volume with mixed-case number."""
    page = page if page is not None else (19 if index % 3 else 12)
    volume = volume or ("NL7" if index % 2 else "nl7")
    return {"kind": "evidence", "active": True, "edition": "FC-081", "edition_rev": 1,
            "revision": 1, "id": f"EV-{1000 + index:05d}", "origin": "north-library-slips",
            "type": "catalog_copy", "locator": f"{volume}-{page}", "supports": True}


class CitationTests(CatalogCase):
    def ingest(self, records):
        generation = self.seed()
        self.edit("ingest", {"events": [{"id": row["id"], "sequence": 1, "record": row}
                                        for row in records]}, "citation-intake")
        self.edit("publish", {"revision": 1, "expected_generation": generation}, "citation-publish")
        return self.catalog.search(VIEWER, QUERY)["items"][0]

    def test_locator_parsing_and_page_rewrite(self):
        self.assertEqual(parse_locator("NL7-19"), ("NL7", 19))
        self.assertEqual(parse_locator("NL7 p.19"), ("NL7", 19))
        self.assertEqual(parse_locator("NL7"), ("NL7", None))
        self.assertEqual(with_page("NL7-12", 31), "NL7-31")
        self.assertEqual(normalize_volume("nL7"), normalize_volume("NL7"))

    def test_one_slot_per_volume_despite_mixed_case_slips(self):
        records = [EDITION, PAGE_12, PAGE_19] + [slip(i) for i in range(400)]
        item = self.ingest(records)
        self.assertEqual(len(item["citations"]), 1)
        citation = item["citations"][0]
        self.assertEqual(citation["volume_key"], normalize_volume("NL7"))
        self.assertEqual(citation["records"], 402)
        self.assertEqual(citation["transcriptions"], 400)
        self.assertEqual(citation["physical"], True)

    def test_case_variant_is_not_a_separate_volume(self):
        records = [EDITION, PAGE_12, PAGE_19,
                   slip(1, volume="nl7"), slip(2, volume="Nl7"), slip(3, volume="NL7")]
        item = self.ingest(records)
        self.assertEqual([slot["volume_key"] for slot in item["citations"]],
                         [normalize_volume("NL7")])

    def test_seal_page_outranks_complete_inscription(self):
        # Page 19 has the only original seal but only half an inscription;
        # page 12 has a complete inscription and a worn seal.
        item = self.ingest([EDITION, PAGE_12, PAGE_19])
        citation = item["citations"][0]
        self.assertEqual(citation["shoot_page"], 19)
        self.assertEqual(citation["page"], 19)
        self.assertEqual(citation["basis"], "seal+inscription")
        self.assertEqual(citation["pages"], [12, 19])

    def test_complete_inscription_breaks_a_seal_tie(self):
        complete = {**PAGE_12, "id": "EV-9021", "locator": "NL7-21",
                    "note": "题款齐全，原印完整"}
        partial = {**PAGE_19, "id": "EV-9022", "locator": "NL7-22",
                   "note": "只剩半行题款，原印完整"}
        item = self.ingest([EDITION, partial, complete])
        self.assertEqual(item["citations"][0]["shoot_page"], 21)

    def test_volume_without_registered_pages_keeps_its_slot(self):
        only_slips = [EDITION, slip(1, page=8, volume="nl7")]
        # A slip-only volume is still a real book and must not be dropped.
        item = self.ingest(only_slips)
        self.assertEqual(len(item["citations"]), 1)
        citation = item["citations"][0]
        self.assertFalse(citation["physical"])
        self.assertEqual(citation["shoot_page"], 8)

    def test_distinct_volumes_keep_distinct_slots(self):
        east = {**PAGE_12, "id": "EV-9030", "origin": "east-library", "locator": "EL2-3"}
        records = [EDITION, PAGE_12, PAGE_19, east]
        item = self.ingest(records)
        self.assertEqual(sorted(slot["volume_key"] for slot in item["citations"]),
                         sorted([normalize_volume("NL7"), normalize_volume("EL2")]))
        # One slot per volume even though the two case variants share a page.
        self.assertEqual(len(item["citations"]), 2)


class RemountTests(CatalogCase):
    def setup_catalog(self, slips=0):
        generation = self.seed()
        records = [EDITION, PAGE_12, PAGE_19] + [slip(i) for i in range(slips)]
        self.edit("ingest", {"events": [{"id": row["id"], "sequence": 1, "record": row}
                                        for row in records]}, "remount-intake")
        published = self.edit("publish", {"revision": 1, "expected_generation": generation},
                              "remount-publish")
        return published["generation"]

    def page(self):
        return self.catalog.search(VIEWER, QUERY)["items"][0]["citations"][0]["shoot_page"]

    def refile(self, generation, page=31, key="remount", volume="nl7"):
        return self.edit("operate", {"command": "refile_page",
                                     "payload": {"edition": "FC-081", "edition_revision": 1,
                                                 "volume": volume, "page": page,
                                                 "reason": "重裱后题款与原印一并移到31页"},
                                     "expected_generation": generation}, key)

    def test_failed_switch_keeps_old_page_and_retry_moves_to_31(self):
        generation = self.setup_catalog()
        self.assertEqual(self.page(), 19)
        with self.assertRaisesRegex(Conflict, "Publication changed"):
            self.refile(generation + 5, key="stale-switch")
        self.assertEqual(self.page(), 19)
        result = self.refile(generation)
        self.assertEqual(result["generation"], generation + 1)
        self.assertEqual(self.page(), 31)

    def test_only_registered_page_records_move_and_slips_stay(self):
        generation = self.setup_catalog(slips=12)
        self.refile(generation)
        self.assertEqual(self.page(), 31)
        with self.catalog.store.transaction() as db:
            rows = [row[2] for row in rows_at_head(db) if row[2].get("edition") == "FC-081"]
        registered = [row for row in rows if row["type"] == "plate_register"]
        copies = [row for row in rows if row["type"] == "catalog_copy"]
        self.assertEqual({row["locator"] for row in registered}, {"NL7-31"})
        self.assertEqual({row.get("previous_page") for row in registered}, {12, 19})
        # Archived slips keep their historic pages and mixed-case volume numbers.
        self.assertTrue(all(row["locator"].endswith(("-12", "-19")) for row in copies))
        self.assertEqual(len(copies), 12)

    def test_retrying_the_same_slip_adds_no_release(self):
        generation = self.setup_catalog()
        first = self.refile(generation)
        releases = len(self.catalog.info(PUBLISHER)["releases"])
        again = self.refile(generation)
        self.assertEqual(again["generation"], first["generation"])
        self.assertEqual(len(self.catalog.info(PUBLISHER)["releases"]), releases)

    def test_resubmitting_the_same_page_change_with_a_new_key_is_a_noop(self):
        generation = self.setup_catalog()
        first = self.refile(generation, key="first-slip")
        releases = len(self.catalog.info(PUBLISHER)["releases"])
        current = self.catalog.status()["generation"]
        again = self.refile(current, key="second-slip")
        self.assertEqual(again["generation"], first["generation"])
        self.assertEqual(again["changed"], [])
        self.assertEqual(self.catalog.status()["generation"], current)
        self.assertEqual(len(self.catalog.info(PUBLISHER)["releases"]), releases)
        self.assertEqual(self.page(), 31)

    def test_unknown_volume_and_stale_edition_fail_without_change(self):
        generation = self.setup_catalog()
        with self.assertRaises(BusinessError):
            self.refile(generation, key="missing-volume", volume="ZZ9")
        with self.assertRaises(BusinessError):
            self.edit("operate", {"command": "refile_page",
                                  "payload": {"edition": "FC-081", "edition_revision": 2,
                                              "volume": "NL7", "page": 31,
                                              "reason": "重裱后题款与原印一并移到31页"},
                                  "expected_generation": generation}, "stale-edition")
        self.assertEqual(self.page(), 19)

    def test_viewer_cannot_file_a_page_change(self):
        generation = self.setup_catalog()
        with self.assertRaises(Forbidden):
            self.catalog.edit(VIEWER, "operate", {"command": "refile_page",
                                                 "payload": {"edition": "FC-081", "edition_revision": 1,
                                                             "volume": "NL7", "page": 31,
                                                             "reason": "重裱后题款与原印一并移到31页"},
                                                 "expected_generation": generation}, "viewer-switch")


class CitationLatencyTests(CatalogCase):
    def test_three_editors_query_p95_under_25ms_with_400_slips(self):
        generation = self.seed()
        records = [EDITION, PAGE_12, PAGE_19] + [slip(i) for i in range(400)]
        self.edit("ingest", {"events": [{"id": row["id"], "sequence": 1, "record": row}
                                        for row in records]}, "latency-intake")
        self.edit("publish", {"revision": 1, "expected_generation": generation}, "latency-publish")
        readers = [Actor(f"editor-{index}", "editor") for index in range(3)]
        for actor in readers:
            self.catalog.search(actor, QUERY)
        latencies = []
        barrier = threading.Barrier(len(readers))

        def read(actor):
            barrier.wait(timeout=5)
            for _ in range(20):
                start = time.perf_counter()
                self.catalog.search(actor, QUERY)
                latencies.append((time.perf_counter() - start) * 1000)

        threads = [threading.Thread(target=read, args=(actor,)) for actor in readers]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len(latencies), 60)
        latencies.sort()
        p95 = latencies[math.ceil(0.95 * len(latencies)) - 1]
        self.assertLessEqual(p95, 25.0, f"p95 {p95:.1f}ms exceeds 25ms")


class CitationPolicyTests(CatalogCase):
    def test_policy_can_reverse_the_priority_without_changing_slots(self):
        records = [EDITION, PAGE_12, PAGE_19]
        seal_first = citations_for_edition(EDITION, records, policy={"shoot_priority": ["seal", "inscription"]})
        text_first = citations_for_edition(EDITION, records, policy={"shoot_priority": ["inscription", "seal"]})
        self.assertEqual(seal_first[0]["page"], 19)
        self.assertEqual(text_first[0]["page"], 12)
        self.assertEqual(len(seal_first), len(text_first))
