import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests._stubs import install; install()
from booklover.ai import research_pack as rp

CANDS = [
    {"book_id": 1, "book_title": "A", "author": "X", "page": 10,
     "text": "the night of decree is better than a thousand months"},
    {"book_id": 1, "book_title": "A", "author": "X", "page": 10,
     "text": "decree decree decree night"},
    {"book_id": 2, "book_title": "B", "author": "Y", "page": 5,
     "text": "unrelated cooking recipe"},
]

class TestResearchPack(unittest.TestCase):
    def test_tokenize_drops_stopwords(self):
        toks = rp.tokenize_query("what does the book say about decree")
        self.assertIn("decree", toks)
        self.assertNotIn("the", toks)
    def test_rank_dedupes_and_numbers(self):
        ranked = rp.rank_candidates(["decree", "night"], CANDS)
        self.assertEqual(len(ranked), 1)
        self.assertEqual(ranked[0]["id"], "S1")
    def test_validate_citations(self):
        v = rp.validate_citations("claim [S1] and [S9]", [{"id": "S1"}])
        self.assertEqual(v["used"], ["S1"])
        self.assertEqual(v["unknown"], ["S9"])
    def test_renderers_escape(self):
        qas = [rp.qa_record("<q>", "ans [S1]",
                            rp.rank_candidates(["decree"], CANDS), "all")]
        md = rp.render_markdown(qas)
        html = rp.render_html(qas)
        self.assertIn("[S1]", md)
        self.assertIn("&lt;q&gt;", html)
        self.assertNotIn("<q>", html)
    def test_prompt_grounded(self):
        system, user = rp.build_grounded_prompt(
            "q", rp.rank_candidates(["decree"], CANDS))
        self.assertIn("ONLY", system)
        self.assertIn("[S1]", user)

if __name__ == "__main__":
    unittest.main()
