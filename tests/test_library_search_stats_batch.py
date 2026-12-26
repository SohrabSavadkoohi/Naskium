import json, sqlite3, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests._stubs import install; install()

from booklover.normalization import matches_title_author
from booklover.i18n import TRANSLATIONS
from booklover.core import reading_sessions as rs
import importlib
bm = importlib.import_module("booklover.features.batch_metadata")
from booklover.features import stats


class TestTitleAuthorSearch(unittest.TestCase):
    def test_arabic_persian_letters_and_diacritics(self):
        self.assertTrue(matches_title_author("تفسيرُ الميزان", "طباطبايي", "تفسیر المیزان"))
        self.assertTrue(matches_title_author("کتاب الکافی", "کلینی", "كتاب الكافي"))
    def test_author_and_token_and(self):
        self.assertTrue(matches_title_author("Key Terms of the Qur'an", "Nicolai Sinai", "sinai terms"))
        self.assertFalse(matches_title_author("Key Terms", "Sinai", "sinai neuwirth"))
    def test_case_punct_empty(self):
        self.assertTrue(matches_title_author("Key-Terms!", "SINAI", "key terms"))
        self.assertTrue(matches_title_author("anything", "anyone", "  "))
        self.assertFalse(matches_title_author("Key Terms", "Sinai", "zzz"))
    def test_placeholder_i18n_all_langs(self):
        entry = TRANSLATIONS["lib_search_placeholder"]
        self.assertEqual(set(entry), {"en", "fa", "ar"})
        self.assertTrue(all(entry.values()))


def _make_db(folder):
    db_path = Path(folder) / "store.db"
    con = sqlite3.connect(db_path)
    con.execute("""CREATE TABLE books(id INTEGER PRIMARY KEY, title TEXT, author TEXT,
                   lang TEXT, publisher TEXT, year TEXT, isbn TEXT,
                   description TEXT, cover_url TEXT)""")
    con.executemany("INSERT INTO books VALUES (?,?,?,?,?,?,?,?,?)", [
        (1, "Book One", "", "fa", "", "", "", "", ""),
        (2, "Book Two", "Known Author", "fa", "Pub", "", "", "", ""),
        (3, "Book Three", "", "ar", "", "", "", "", ""),
    ])
    con.commit(); con.close()
    return db_path


class TestBatchMetadataUndo(unittest.TestCase):
    def test_backup_log_empty_only_and_undo(self):
        with tempfile.TemporaryDirectory() as td:
            db_path = _make_db(td)
            cand = {"author": "New Author", "publisher": "New Pub", "year": "1400",
                    "isbn": "", "description": "desc", "cover_url": "",
                    "source": "Google Books"}
            done, skipped, none = bm.batch_metadata(
                "fa", fetch=lambda *a: dict(cand), db_path=db_path)
            self.assertEqual((done, skipped, none), (2, 1, 0))
            backups = list((Path(td) / "backups").glob("store-*.db"))
            self.assertEqual(len(backups), 1)
            log = json.loads((Path(td) / "backups" / bm.LOG_NAME)
                             .read_text(encoding="utf-8"))
            fields = {(c["book_id"], c["field"]) for c in log["changes"]}
            self.assertIn((1, "author"), fields)
            self.assertNotIn((2, "author"), fields)     # was not empty
            self.assertNotIn((2, "publisher"), fields)  # was not empty
            self.assertTrue(all(c["old"] == "" and c["source"] == "Google Books"
                                for c in log["changes"]))
            # A later manual edit must survive the undo.
            con = sqlite3.connect(db_path)
            con.execute("UPDATE books SET author='Manual' WHERE id=1"); con.commit()
            restored = bm.undo_last_batch(db_path=db_path)
            self.assertEqual(restored, len(log["changes"]) - 1)
            row = con.execute("SELECT author, publisher, year FROM books WHERE id=1").fetchone()
            self.assertEqual(row, ("Manual", "", ""))
            row2 = con.execute("SELECT author, publisher FROM books WHERE id=2").fetchone()
            self.assertEqual(row2, ("Known Author", "Pub"))
            con.close()
            self.assertEqual(bm.undo_last_batch(db_path=db_path), 0)  # log consumed

    def test_backup_prunes_to_keep(self):
        with tempfile.TemporaryDirectory() as td:
            db_path = _make_db(td)
            folder = Path(td) / "backups"; folder.mkdir()
            for i in range(5):
                (folder / f"store-2026010{i}-000000.db").write_bytes(b"x")
            bm.backup_store_db(db_path, keep=3)
            self.assertEqual(len(list(folder.glob("store-*.db"))), 3)


class TestReadingSessions(unittest.TestCase):
    def test_record_accumulates_atomically(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "reading_stats.json"
            rs.record_session("7", 120, pages_read=4, last_page=10,
                              total_pages=100, title="T", path=path)
            entry = rs.record_session("7", 60, pages_read=2, last_page=12, path=path)
            self.assertEqual((entry["seconds"], entry["pages_read"],
                              entry["sessions"], entry["last_page"]),
                             (180.0, 6, 2, 12))
            self.assertFalse(path.with_suffix(".tmp").exists())
            self.assertIsNone(rs.record_session("7", 0.5, path=path))

    def test_pure_helpers(self):
        self.assertEqual(rs.pages_delta(10, 11), 1)
        self.assertEqual(rs.pages_delta(10, 60), 0)   # jump, not reading
        self.assertEqual(rs.pages_delta(10, 9), 0)
        self.assertEqual(rs.reading_speed(30, 3600), 30.0)
        self.assertIsNone(rs.reading_speed(30, 30))   # too little data
        self.assertEqual(rs.format_duration(3725), "1:02:05")
        self.assertEqual(rs.format_duration(125), "2:05")

    def test_stats_unfinished_with_time_and_speed(self):
        books = [{"id": 1, "title": "Half", "pages": 100, "done_pages": 100,
                  "path": "half.pdf"},
                 {"id": 2, "title": "Unread", "pages": 50, "done_pages": 50,
                  "path": "unread.pdf"}]
        with tempfile.TemporaryDirectory() as td:
            spath = Path(td) / "reading_stats.json"
            rs.record_session("1", 3600, pages_read=40, last_page=40,
                              total_pages=100, path=spath)
            with mock.patch.object(stats, "_books", return_value=books):
                total, done, unfinished, has_data = stats.reading_stats(
                    sessions_path=spath, progress_path=Path(td) / "none.json")
            self.assertTrue(has_data)
            self.assertEqual(len(unfinished), 1)
            u = unfinished[0]
            self.assertEqual((u["title"], u["done"], u["pages"], u["speed"]),
                             ("Half", 40, 100, 40.0))


if __name__ == "__main__":
    unittest.main()
