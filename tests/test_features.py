import sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests._stubs import install; install()

from booklover.features.common import _norm
from booklover.features import duplicates, index_search, backup
import booklover.features_extra as shim

BOOKS = [
    {"id": 1, "title": "تفسیر المیزان", "author": "طباطبایی", "isbn": "978-1",
     "publisher": "A", "year": "1400", "path": "", "description": "quran commentary"},
    {"id": 2, "title": "تفسير الميزان", "author": "طباطبايي", "isbn": "9781",
     "publisher": "B", "year": "1410", "path": "", "description": "other edition"},
    {"id": 3, "title": "Key Terms", "author": "Sinai", "isbn": "",
     "publisher": "C", "year": "2020", "path": "", "description": "quran terms glossary"},
]

class TestNorm(unittest.TestCase):
    def test_arabic_letters_unified(self):
        self.assertEqual(_norm("تفسير الميزان"), _norm("تفسیر المیزان"))
    def test_diacritics_and_punct(self):
        self.assertEqual(_norm("  Key-Terms! "), "key terms")
    def test_none(self):
        self.assertEqual(_norm(None), "")

class TestDuplicates(unittest.TestCase):
    def test_report_only_groups_editions(self):
        with mock.patch.object(duplicates, "_books", return_value=BOOKS):
            groups = duplicates.find_duplicates()
        flat = [tuple(sorted(b["id"] for b in items)) for _, items in groups]
        self.assertIn((1, 2), flat)
        self.assertNotIn((1, 2, 3), flat)

class TestSemantic(unittest.TestCase):
    def test_ranking(self):
        with mock.patch.object(index_search, "_books", return_value=BOOKS):
            res = index_search.semantic_search("quran glossary")
        self.assertEqual(res[0]["id"], 3)
    def test_no_match(self):
        with mock.patch.object(index_search, "_books", return_value=BOOKS):
            self.assertEqual(index_search.semantic_search("zzzqqq"), [])

class TestBackupSafety(unittest.TestCase):
    def test_unsafe_path_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            evil = Path(td) / "evil.zip"
            with zipfile.ZipFile(evil, "w") as z:
                z.writestr("../escape.txt", "x")
            with mock.patch.object(backup, "get_resources_dir",
                                   return_value=Path(td) / "res"):
                (Path(td) / "res").mkdir()
                with self.assertRaises(ValueError):
                    backup.restore_backup(str(evil))
    def test_safe_restore(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "ok.zip"; res = Path(td) / "res"; res.mkdir()
            with zipfile.ZipFile(src, "w") as z:
                z.writestr("store/progress.json", "{}")
            with mock.patch.object(backup, "get_resources_dir", return_value=res):
                backup.restore_backup(str(src))
            self.assertTrue((res / "store/progress.json").exists())

class TestShim(unittest.TestCase):
    def test_public_names(self):
        for name in ("ToolsDialog", "batch_metadata", "find_duplicates",
                     "make_backup", "restore_backup", "reading_stats",
                     "export_notes_pdf", "export_notes_docx", "index_status",
                     "semantic_search", "API", "LANGS"):
            self.assertTrue(hasattr(shim, name), name)

if __name__ == "__main__":
    unittest.main()
