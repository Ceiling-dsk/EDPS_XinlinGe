import unittest
from datetime import date
from urllib.parse import parse_qs, urlparse

import radar_crossref as crossref
from update_radar import paper_keys, select_papers, validate_edition


DAY = date(2026, 12, 7)


def record(journal, n):
    issn, name, _, category = journal
    topic = "student feedback in classrooms" if category == "direct" else "model evaluation benchmarks"
    return {
        "DOI": f"10.1234/{issn}-{n}", "type": "journal-article", "ISSN": [issn],
        "title": [f"Evaluating {topic} with a language model in a new study {n}"],
        "container-title": [name], "published": {"date-parts": [[2025, 2, 5]]},
        "abstract": f"<jats:title>Abstract</jats:title><jats:p>This study uses artificial intelligence to investigate {topic} using observed data. "
                    "We assessed whether the proposed approach produced reliable and useful feedback across different settings. "
                    "The findings identify challenges for future research.</jats:p>",
    }


class CrossrefTests(unittest.TestCase):
    def test_metadata_provenance_and_split(self):
        for journal in crossref.JOURNALS:
            item = record(journal, 7)
            paper = crossref.candidate_from_crossref(item, journal, DAY)
            self.assertEqual(paper["category"], journal[3])
            self.assertEqual(paper["year"], 2025)
            self.assertTrue(paper["source"]["url"].startswith("https://api.crossref.org/works/"))
            self.assertEqual(paper["summary_method"], "extractive")
            self.assertEqual(len(paper["summary"]), 2)
            self.assertTrue(paper["summary"][0].startswith("This study"))
            self.assertTrue(all(sentence in paper["_abstract"] for sentence in paper["summary"]))

    def test_rejects_unverified_or_unsuitable_records(self):
        journal = crossref.JOURNALS[0]
        item = record(journal, 7)
        for changes in ({"ISSN": []}, {"container-title": ["A different source"]},
                        {"published": {"date-parts": [[2026]]}},
                        {"published": {"date-parts": [[2026, 12, 8]]}},
                        {"type": "book-review"}, {"update-to": [{"type": "retraction"}]},
                        {"updated-by": [{"type": "retraction"}]}, {"language": "fr"},
                        {"abstract": ""}, {"DOI": "10.123/fake"}, {"title": ["Correction: an AI study"]}):
            with self.subTest(changes=changes):
                self.assertIsNone(crossref.candidate_from_crossref(dict(item, **changes), journal, DAY))

    def test_crossref_throttle_preserves_verified_papers_and_stops_requests(self):
        calls = []
        def getter(url):
            calls.append(url)
            if len(calls) == 1:
                return {"message": {"items": [record(crossref.JOURNALS[0], 1)]}}
            raise crossref.RateLimitError("HTTP 429")
        papers = crossref.collect_crossref_candidates(DAY, getter=getter)
        self.assertEqual(len(papers), 1)
        self.assertEqual(len(calls), 2)
        with self.assertRaises(crossref.RateLimitError):
            crossref.collect_crossref_candidates(DAY, getter=getter)

    def test_depleted_latest_results_rotate_into_older_records(self):
        offsets = []
        def getter(url):
            parsed = urlparse(url)
            issn = parsed.path.split("/")[2]
            offset = int(parse_qs(parsed.query)["offset"][0])
            offsets.append(offset)
            journal = next(j for j in crossref.JOURNALS if j[0] == issn)
            items = [record(journal, n) for n in range(offset, offset + crossref.PAGE_SIZE)]
            return {"message": {"items": items, "total-results": 420}}
        seen = set()
        for journal in crossref.JOURNALS:
            for n in range(crossref.PAGE_SIZE):
                seen.update(paper_keys({"doi": record(journal, n)["DOI"]}))
        candidates = crossref.collect_crossref_candidates(DAY, getter=getter, seen_keys=seen)
        self.assertEqual(len(offsets), 2 * len(crossref.JOURNALS))
        self.assertTrue(all(crossref.PAGE_SIZE <= n < 420 for n in offsets[len(crossref.JOURNALS):]))
        self.assertEqual(len(select_papers(candidates, seen, DAY)), 5)

    def test_default_fallback_deduplicates_both_sources_and_returns_full_edition(self):
        exact = record(crossref.JOURNALS[0], 0)
        seen = paper_keys({"id": "W123", "doi": exact["DOI"]})
        calls = []
        def getter(url):
            parsed = urlparse(url)
            issn = parsed.path.split("/")[2]
            calls.append(issn)
            self.assertEqual(parse_qs(parsed.query)["offset"], ["0"])
            journal = next(j for j in crossref.JOURNALS if j[0] == issn)
            records = [record(journal, n) for n in range(6)]
            return {"message": {"items": records + records}}
        candidates = crossref.collect_crossref_candidates(DAY, seen_keys=seen, getter=getter)
        self.assertEqual(len(calls), len(crossref.JOURNALS))
        self.assertTrue(all(not (paper_keys(p) & seen) for p in candidates))
        self.assertEqual(len(candidates), len({p["doi"] for p in candidates}))
        chosen = select_papers(candidates, seen, DAY)
        validate_edition({"date": str(DAY), "schema_version": 1, "papers": chosen})


if __name__ == "__main__":
    unittest.main()
