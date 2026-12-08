"""Offline contract and failure-path checks for the daily Research Radar."""
from datetime import date
import json
from pathlib import Path
import tempfile
from urllib.parse import parse_qs, urlparse
import unittest
from urllib.error import HTTPError
from unittest.mock import patch

import update_radar as radar

TODAY = date(2026, 12, 4)
ABSTRACT = ("This study investigates how students use artificial intelligence for feedback in an educational setting. "
            "We compare several ways to design feedback and discuss questions for future research. "
            "The paper describes the study context and limitations in detail.")


def inverted(text):
    result = {}
    for i, word in enumerate(text.split()):
        result.setdefault(word, []).append(i)
    return result


def work(n=1, direct=True):
    abstract = ABSTRACT if direct else ("This study investigates human AI collaboration and feedback during complex decision tasks. "
                                       "We compare several interaction designs and discuss evaluation methods for future research. "
                                       "The paper describes the study context and limitations in detail.")
    return {"id": f"https://openalex.org/W{n}", "doi": f"https://doi.org/10.1000/paper-{n}",
            "title": f"Student AI feedback research study {n}" if direct else f"Human AI collaboration and feedback research study {n}", "publication_year": 2025,
            "publication_date": "2025-05-01", "language": "en", "abstract_inverted_index": inverted(abstract),
            "primary_location": {"source": {"display_name": "Proceedings of Learning at Scale" if direct else "Proceedings of the CHI Conference on Human Factors in Computing Systems"},
                                 "landing_page_url": f"https://example.org/paper/{n}"},
            "locations": [], "cited_by_count": 8, "type": "article"}


def paper(n, direct=True):
    return radar.candidate_from_work(work(n, direct), TODAY)


def candidates():
    return [paper(1), paper(2), paper(3), paper(4, False), paper(5, False)]


def edition(day="2026-12-03"):
    return {"schema_version": 1, "date": day, "generated_at": "2026-12-03T15:17:00Z",
            "papers": [{k: v for k, v in p.items() if not k.startswith("_")} for p in candidates()]}


class CandidateTests(unittest.TestCase):
    def test_reconstructs_source_abstract_and_keeps_two_complete_sentences(self):
        self.assertEqual(radar.restore_abstract(inverted(ABSTRACT)), ABSTRACT)
        p = paper(1)
        self.assertEqual(p["summary_method"], "extractive")
        self.assertEqual(len(p["summary"]), 2)
        self.assertTrue(p["summary"][0] in ABSTRACT)
        self.assertIn("reading prompt", p["education_relevance"])

    def test_rejects_malformed_abstract_indices(self):
        self.assertEqual(radar.restore_abstract({"a": [0], "b": [0]}), "")
        self.assertEqual(radar.restore_abstract({"a": [0], "b": [2]}), "")
        self.assertEqual(radar.restore_abstract({"a": [-1]}), "")

    def test_english_source_metadata_and_excerpts_are_required(self):
        for language in ("fr", "zh", None):
            with self.subTest(language=language):
                self.assertIsNone(radar.candidate_from_work(dict(work(), language=language), TODAY))
        bilingual = "This study examines 教育中的人工智能 to understand student feedback. " + ABSTRACT
        self.assertIsNone(radar.candidate_from_work(dict(work(), abstract_inverted_index=inverted(bilingual)), TODAY))

    def test_venue_must_be_in_source_not_abstract_or_title(self):
        w = work()
        w["title"] = "CHI LAK AIED: Student feedback"
        w["primary_location"]["source"]["display_name"] = "Unrelated journal"
        self.assertIsNone(radar.candidate_from_work(w, TODAY))

    def test_repository_full_citation_cannot_override_primary_journal(self):
        # Regression: actual OpenAlex W4280651558. Monash stores a full citation
        # containing "Artificial Intelligence in education", which is a title,
        # not evidence this Computers and Education: AI article appeared at AIED.
        w = work()
        w["title"] = "Explainable Artificial Intelligence in education"
        w["doi"] = "https://doi.org/10.1016/j.caeai.2022.100074"
        w["primary_location"]["source"] = {"display_name": "Computers and Education: Artificial Intelligence", "type": "journal"}
        w["locations"] = [{"source": {"display_name": "Monash University Research Portal", "type": "repository"},
                           "raw_source_name": "Khosravi et al. (2022). Explainable Artificial Intelligence in education. Computers and Education: Artificial Intelligence. https://doi.org/10.1016/j.caeai.2022.100074"}]
        self.assertEqual(radar.identify_venue(w)[0], "Computers & Education: AI")
        self.assertEqual(radar.candidate_from_work(w, TODAY)["venue"], "Computers & Education: AI")

    def test_repository_as_primary_cannot_invent_venue_from_raw_citation(self):
        w = work()
        w["primary_location"] = {"source": {"display_name": "Institutional repository", "type": "repository"}, "raw_source_name": "AAAI 2025"}
        self.assertIsNone(radar.identify_venue(w)[0])

    def test_raw_proceedings_name_can_identify_venue(self):
        w = work()
        w["primary_location"] = {"source": {"display_name": "ACM"}, "raw_source_name": "Proceedings of the Learning at Scale Conference"}
        self.assertEqual(radar.candidate_from_work(w, TODAY)["venue"], "L@S")

    def test_rejects_future_retracted_and_inconsistent_publications(self):
        for changes in ({"publication_date": "2026-12-05", "publication_year": 2026},
                        {"is_retracted": True}, {"publication_year": 2024}, {"type": "book"}):
            with self.subTest(changes=changes):
                self.assertIsNone(radar.candidate_from_work(dict(work(), **changes), TODAY))

    def test_education_in_cross_domain_venue_is_direct(self):
        w = work(9, False)
        w["abstract_inverted_index"] = inverted(ABSTRACT)
        self.assertEqual(radar.candidate_from_work(w, TODAY)["category"], "direct")

    def test_student_teacher_distillation_is_not_human_education(self):
        w = work(9, False)
        w["abstract_inverted_index"] = inverted("This study evaluates a student model using a teacher model for language model distillation. We compare feedback generation across several machine learning tasks and benchmark model reasoning. Our evaluation identifies open questions about model reliability.")
        self.assertEqual(radar.candidate_from_work(w, TODAY)["category"], "transfer")

    def test_http_only_source_or_original_link_is_rejected(self):
        w = work()
        w["doi"] = None
        w["primary_location"]["landing_page_url"] = "http://example.org/paper/1"
        self.assertIsNone(radar.candidate_from_work(w, TODAY))

    def test_transfer_relevance_explicitly_labels_hypothesis(self):
        self.assertIn("research hypothesis", paper(9, False)["education_relevance"])


class DiscoveryTests(unittest.TestCase):
    def test_category_reserves_stop_further_searches(self):
        queries = []
        def getter(url, **kwargs):
            query = parse_qs(urlparse(url).query)["search"][0]
            queries.append(query)
            direct = query in radar.SEARCHES[:6]
            start, count = (1, radar.DIRECT_RESERVE) if direct else (1001, radar.TRANSFER_RESERVE)
            return {"results": [work(n, direct) for n in range(start, start + count)]}

        pool = radar.collect_candidates(TODAY, getter=getter, sleeper=lambda _: None)
        self.assertEqual(len(queries), 2)
        self.assertIn(queries[0], radar.SEARCHES[:6])
        self.assertIn(queries[1], radar.SEARCHES[6:])
        self.assertEqual(len(radar.select_papers(pool, set(), TODAY)), 5)

    def test_recent_and_historical_routes_are_bounded_and_rotated(self):
        def routes(day):
            queries, sources = [], []
            def getter(url, **kwargs):
                params = parse_qs(urlparse(url).query)
                if urlparse(url).path == "/sources":
                    sources.append(params["search"][0])
                else:
                    queries.append((params["search"][0], params["sort"][0], params["page"][0]))
                return {"results": []}
            radar.collect_candidates(day, getter=getter, sleeper=lambda _: None)
            return queries, sources

        first, journals = routes(TODAY)
        self.assertEqual(len(first), 8)
        self.assertEqual(len(journals), 2)
        self.assertEqual({sort for _, sort, _ in first}, {"publication_date:desc", "cited_by_count:desc"})
        self.assertEqual({page for _, _, page in first}, {"1"})
        following, next_journals = routes(date(2026, 12, 5))
        self.assertNotEqual(journals, next_journals)
        self.assertNotEqual({q for q, _, _ in first}, {q for q, _, _ in following})

    def test_429_retains_verified_candidates_and_stops_collection(self):
        responses = [[work(i) for i in range(1, 4)], [work(4, False), work(5, False)]]
        def getter(url, **kwargs):
            if not responses:
                raise radar.RateLimitError("limited")
            return {"results": responses.pop(0)}

        pool = radar.collect_candidates(TODAY, getter=getter, sleeper=lambda _: None)
        self.assertEqual(len(radar.select_papers(pool, set(), TODAY)), 5)
        # Two versions of the same work cannot fill two slots.
        responses.extend([[work(1), work(2), dict(work(3), doi=work(2)["doi"])],
                          [work(4, False), work(5, False)]])
        with self.assertRaises(radar.RateLimitError) as error:
            radar.collect_candidates(TODAY, seen_keys=radar.paper_keys(paper(1)), getter=getter, sleeper=lambda _: None)
        self.assertEqual([p["id"] for p in error.exception.candidates], ["W2", "W4", "W5"])

    def test_rate_limit_makes_no_early_retry(self):
        url = "https://example.org/works"
        attempts = []
        def opener(request, timeout):
            attempts.append(request.full_url)
            raise HTTPError(url, 429, "Too many requests", {"Retry-After": "7200"}, None)
        with self.assertRaises(radar.RateLimitError):
            radar.get_json(url, opener=opener, sleeper=lambda _: self.fail("Unexpected retry"))
        self.assertEqual(attempts, [url])

    def test_source_discovery_requires_exact_name_and_journal_type(self):
        responses = [{"id": "https://openalex.org/S2", "display_name": "International Journal of Artificial Intelligence in Education Research", "type": "journal"},
                     {"id": "https://openalex.org/S3", "display_name": "International Journal of Artificial Intelligence in Education", "type": "repository"},
                     {"id": "https://openalex.org/S171267539", "display_name": "International Journal of Artificial Intelligence in Education", "type": "journal"}]
        with patch.object(radar, "EDUCATION_SOURCES", radar.EDUCATION_SOURCES[:1]):
            found = radar.discover_education_sources(getter=lambda *a, **kw: {"results": responses}, sleeper=lambda _: None)
        self.assertEqual(found, ["S171267539"])

    def test_seen_history_expands_source_pages_until_new_candidates_exist(self):
        calls = []
        def getter(url, **kwargs):
            params = parse_qs(urlparse(url).query)
            if urlparse(url).path == "/sources":
                return {"results": [{"id": "https://openalex.org/S171267539", "display_name": radar.EDUCATION_SOURCES[0][0], "type": "journal"}]}
            self.assertIn("language:en", params["filter"][0].split(","))
            self.assertIn("language", params["select"][0].split(","))
            if "primary_location.source.id" not in params.get("filter", [""])[0]:
                return {"results": []}
            page = int(params.get("page", ["1"])[0])
            calls.append(page)
            rows = []
            for n in range((page - 1) * 100 + 1, page * 100 + 1):
                w = work(n)
                w["primary_location"]["source"] = {"display_name": radar.EDUCATION_SOURCES[0][0], "type": "journal"}
                rows.append(w)
            return {"results": rows}
        seen = set().union(*(radar.paper_keys(paper(n)) for n in range(1, 101)))
        with patch.object(radar, "EDUCATION_SOURCES", radar.EDUCATION_SOURCES[:1]):
            found = radar.collect_candidates(TODAY, seen_keys=seen, getter=getter, sleeper=lambda _: None)
        self.assertIn(2, calls)
        self.assertNotIn(3, calls)
        self.assertGreaterEqual(sum(p["category"] == "direct" and not radar.paper_keys(p) & seen for p in found), 30)

    def test_short_source_page_is_not_requested_again(self):
        calls = []
        def getter(url, **kwargs):
            params = parse_qs(urlparse(url).query)
            if urlparse(url).path == "/sources":
                return {"results": [{"id": "https://openalex.org/S171267539", "display_name": radar.EDUCATION_SOURCES[0][0], "type": "journal"}]}
            if "primary_location.source.id" in params.get("filter", [""])[0]:
                calls.append(int(params["page"][0]))
            return {"results": []}
        with patch.object(radar, "EDUCATION_SOURCES", radar.EDUCATION_SOURCES[:1]):
            radar.collect_candidates(TODAY, getter=getter, sleeper=lambda _: None)
        self.assertEqual(calls, [1, 1])

    def test_two_consecutive_editions_have_five_new_papers_each(self):
        pool = [paper(n, direct=n <= 9) for n in range(1, 16)]
        with tempfile.TemporaryDirectory() as tmp:
            radar.update(Path(tmp), date(2026, 12, 3), collector=lambda _: pool, summarizer=lambda p: p)
            radar.update(Path(tmp), TODAY, collector=lambda _: pool, summarizer=lambda p: p)
            first = json.loads((Path(tmp) / "2026-12-03.json").read_text())
            second = json.loads((Path(tmp) / "2026-12-04.json").read_text())
            first_keys = set().union(*(radar.paper_keys(p) for p in first["papers"]))
            second_keys = set().union(*(radar.paper_keys(p) for p in second["papers"]))
            self.assertFalse(first_keys & second_keys)
            radar.validate_edition(first)
            radar.validate_edition(second)


class SelectionTests(unittest.TestCase):
    def test_exact_three_plus_two(self):
        chosen = radar.select_papers(candidates(), set(), TODAY)
        self.assertEqual([p["category"] for p in chosen].count("direct"), 3)
        self.assertEqual([p["category"] for p in chosen].count("transfer"), 2)

    def test_deduplicates_doi_normalized_title_and_versioned_arxiv_url(self):
        a = paper(1)
        for dup in (dict(paper(7), doi="10.1000/paper-1"),
                    dict(paper(8), title="Student AI Feedback: Research Study 1!"),
                    dict(paper(9), url=a["url"] + "?tracking=test")):
            with self.subTest(dup=dup["id"]):
                self.assertTrue(radar.paper_keys(a) & radar.paper_keys(dup))
        self.assertEqual(radar.url_key("http://arxiv.org/pdf/2401.01234v2.pdf"),
                         radar.url_key("https://arxiv.org/abs/2401.01234v1"))

    def test_excludes_entire_recommendation_history(self):
        old_keys = radar.paper_keys(paper(1))
        with self.assertRaises(radar.RadarError):
            radar.select_papers(candidates(), old_keys, TODAY)
        extras = candidates() + [paper(6)]
        self.assertNotIn("W1", [p["id"] for p in radar.select_papers(extras, old_keys, TODAY)])

    def test_refuses_partial_quota(self):
        with self.assertRaises(radar.RadarError):
            radar.select_papers(candidates()[:-1], set(), TODAY)


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_atomic_publication_schema_and_date_index(self):
        radar.publish_edition(self.directory, edition(), [])
        index = json.loads((self.directory / "index.json").read_text())
        for public_file in self.directory.glob('*.json'):
            self.assertEqual(public_file.stat().st_mode & 0o777, 0o644)
        self.assertEqual(index["latest"], "2026-12-03")
        self.assertEqual(index["timezone"], "America/Denver")
        self.assertEqual(index["editions"], [{"date": "2026-12-03", "count": 5}])
        archived = json.loads((self.directory / "2026-12-03.json").read_text())
        self.assertFalse(any(k.startswith("_") for p in archived["papers"] for k in p))

    def test_same_date_retry_does_not_fetch_or_modify(self):
        radar.publish_edition(self.directory, edition(), [])
        before = {p.name: p.read_bytes() for p in self.directory.iterdir()}
        def never(_):
            self.fail("Existing edition must not trigger network collection")
        self.assertFalse(radar.update(self.directory, date(2026, 12, 3), collector=never))
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.directory.iterdir()})

    def test_fetch_failure_preserves_every_existing_byte(self):
        radar.publish_edition(self.directory, edition(), [])
        before = {p.name: p.read_bytes() for p in self.directory.iterdir()}
        def failing(_):
            raise radar.RadarError("simulated API outage")
        with self.assertRaises(radar.RadarError):
            radar.update(self.directory, TODAY, collector=failing)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.directory.iterdir()})

    def test_inadequate_quota_does_not_publish_empty_or_partial_edition(self):
        with self.assertRaises(radar.RadarError):
            radar.update(self.directory, TODAY, collector=lambda _: candidates()[:-1])
        self.assertFalse(list(self.directory.iterdir()))

    def test_index_failure_rolls_back_new_edition_and_retains_old_index(self):
        original = b'{"original":"index"}\n'
        (self.directory / "index.json").write_bytes(original)
        real_writer = radar.atomic_json
        def writer(path, value):
            if path.name == "index.json":
                raise OSError("simulated disk failure")
            real_writer(path, value)
        with patch.object(radar, "atomic_json", side_effect=writer), self.assertRaises(OSError):
            radar.publish_edition(self.directory, edition(), [])
        self.assertEqual((self.directory / "index.json").read_bytes(), original)
        self.assertFalse((self.directory / "2026-12-03.json").exists())

    def test_archive_failure_refuses_to_risk_recommending_duplicates(self):
        (self.directory / "2026-12-02.json").write_text("{broken")
        with self.assertRaises(radar.RadarError):
            radar.update(self.directory, TODAY, collector=lambda _: candidates())

    def test_optional_model_failure_falls_back_to_attributed_excerpts(self):
        with patch.dict("os.environ", {"RADAR_LLM_API_KEY": "fake-test-key", "RADAR_LLM_MODEL": "configured-model"}):
            def fail(*args, **kwargs):
                raise radar.RadarError("service unavailable")
            result = radar.maybe_summarize(paper(1), getter=fail)
            self.assertEqual(result["summary_method"], "extractive")

    def test_model_accepts_english_and_falls_back_on_non_english_fields(self):
        source = paper(1)
        english = {"summary": source["summary"], "education_relevance": "The study suggests ways teachers can assess feedback in class."}
        chinese = "研究团队考察了不同的反馈方式，并分析了学生在课堂上如何使用这些建议。"
        french = "Les chercheurs décrivent plusieurs méthodes pour évaluer les performances scolaires."
        with patch.dict("os.environ", {"RADAR_LLM_API_KEY": "fake-test-key", "RADAR_LLM_MODEL": "configured-model"}):
            for answer in (english, dict(english, summary=[english["summary"][0], french]), dict(english, education_relevance=chinese)):
                with self.subTest(answer=answer):
                    def model_reply(url, *, payload, headers):
                        self.assertIn("in English only", payload["messages"][0]["content"])
                        return {"choices": [{"message": {"content": json.dumps(answer)}}]}
                    result = radar.maybe_summarize(source, getter=model_reply)
                    if answer == english:
                        self.assertEqual(result["summary_method"], "llm")
                        self.assertEqual(result["education_relevance"], english["education_relevance"])
                    else:
                        self.assertEqual(result, source)


class DailySourceRecoveryTests(unittest.TestCase):
    def test_throttled_primary_and_back_up_fill_one_deduplicated_edition(self):
        primary = [paper(1), paper(2), paper(4, False)]
        limit = radar.RateLimitError("HTTP 429")
        limit.candidates = primary
        old = paper(8)
        backup = [dict(paper(7), doi=old["doi"]), dict(paper(9), doi=primary[0]["doi"]),
                  paper(3), paper(5, False)]
        with patch.object(radar, "collect_candidates", side_effect=limit), \
                patch("radar_crossref.collect_crossref_candidates", return_value=backup):
            chosen = radar.select_daily_papers(TODAY, radar.paper_keys(old))
        self.assertEqual(len(chosen), 5)
        self.assertEqual({p["doi"] for p in chosen},
                         {p["doi"] for p in [*primary, paper(3), paper(5, False)]})

    def test_no_back_up_request_for_complete_primary_edition(self):
        with patch.object(radar, "collect_candidates", return_value=candidates()), \
                patch("radar_crossref.collect_crossref_candidates") as backup:
            self.assertEqual(len(radar.select_daily_papers(TODAY, set())), 5)
            backup.assert_not_called()

    def test_incomplete_combined_pool_preserves_current_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            radar.publish_edition(directory, edition(), [])
            before = {p.name: p.read_bytes() for p in directory.iterdir()}
            with patch.object(radar, "collect_candidates", return_value=[]), \
                    patch("radar_crossref.collect_crossref_candidates", return_value=[paper(7)]), \
                    self.assertRaises(radar.InsufficientPapers):
                radar.update(directory, TODAY)
            self.assertEqual(before, {p.name: p.read_bytes() for p in directory.iterdir()})


if __name__ == "__main__":
    unittest.main()
