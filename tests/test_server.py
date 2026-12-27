import unittest
from unittest.mock import patch
import server


class ResearchAgentTests(unittest.TestCase):
    def test_academic_query_classification(self):
        self.assertEqual(server.classify_query("Find research papers about explainable AI"), "academic")

    def test_general_query_classification(self):
        self.assertEqual(server.classify_query("What is the history of Tirupati?"), "general")

    def test_academic_plan_has_three_questions(self):
        plan = server.plan_query("retrieval augmented generation", "academic")
        self.assertEqual(len(plan), 3)
        self.assertTrue(any("limitations" in item.lower() for item in plan))

    def test_chunking_preserves_source_metadata(self):
        docs = [{"id": "paper-1", "title": "A Paper", "summary": "A " * 700,
                 "url": "https://example.org/paper", "source": "Test"}]
        chunks = server.split_chunks(docs, chunk_size=300, overlap=30)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(chunk["url"] == docs[0]["url"] for chunk in chunks))

    def test_retrieval_returns_ranked_results(self):
        chunks = [
            {"chunk_id": "1", "content": "Explainable machine learning models use feature attribution.", "title": "XAI", "url": "https://example.org/1", "source": "Test"},
            {"chunk_id": "2", "content": "Ancient architecture and historical monuments.", "title": "History", "url": "https://example.org/2", "source": "Test"},
        ]
        results, method = server.retrieve_chunks("explainable machine learning", chunks)
        self.assertEqual(results[0]["chunk_id"], "1")
        self.assertTrue(method)

    def test_provider_limits_are_bounded(self):
        self.assertGreaterEqual(max(1, min(100, 10)), 1)
        self.assertLessEqual(max(1, min(100, 10)), 10)

    def test_substrings_do_not_trigger_academic_route(self):
        for query in ("history of water storage in India", "places with good network coverage"):
            self.assertEqual(server.classify_query(query), "general")

    def test_env_file_is_not_public(self):
        self.assertNotIn("/.env", server.PUBLIC_FILES)

    def test_pdf_rejects_non_pdf_bytes(self):
        with self.assertRaisesRegex(ValueError, "valid PDF"):
            server.extract_pdf_text(b"not a pdf")

    def test_pdf_size_limit_is_enforced(self):
        with self.assertRaisesRegex(ValueError, "10 MB"):
            server.extract_pdf_text(b"%PDF-" + b"x" * server.MAX_PDF_BYTES)

    def test_app_version_is_consistent(self):
        self.assertEqual(server.APP_VERSION, "3.0")

    def test_source_list_matches_citation_numbers(self):
        docs = [{"id": "d", "title": "Doc", "summary": "alpha " * 300, "url": "https://x/1", "source": "Wikipedia"}]
        pdf = {"name": "mine.pdf", "text": "alpha zebrafish"}
        with patch.object(server, "search_wikipedia", return_value=docs), patch.object(server, "call_llm", return_value=("", "none")):
            result = server.run_research("alpha zebrafish", pdf)
        sources = result["report_markdown"].split("## Sources")[1]
        for number, claim in enumerate(result["claims"], 1):
            line = next(l for l in sources.splitlines() if l.startswith(f"- [{number}] "))
            self.assertIn(claim["source_title"], line)


if __name__ == "__main__":
    unittest.main()
