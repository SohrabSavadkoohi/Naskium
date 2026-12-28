"""Real-click GUI tests (QTest). Skip cleanly where PyQt6 is unavailable
(e.g. the VM); run for real on the PC:  python -m unittest tests.test_gui_clicks
"""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PyQt6.QtCore import QCoreApplication, QPoint, Qt
    # WebEngine must be imported (or AA_ShareOpenGLContexts set) before any
    # QCoreApplication exists, else carousel import fails on the PC.
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication, QTableWidgetItem
    import PyQt6.QtWebEngineWidgets  # noqa: F401
    HAS_QT = hasattr(QTest, "mouseClick")
except Exception:
    HAS_QT = False

BOOKS = [{"id": 1, "title": "Alpha", "author": "A", "lang": "en"},
         {"id": 2, "title": "Beta", "author": "B", "lang": "fa"},
         {"id": 3, "title": "Gamma", "author": "C", "lang": "ar"}]


@unittest.skipUnless(HAS_QT, "PyQt6 not available (runs on PC)")
class GuiClickTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["naskium-tests"])  # empty argv aborts Chromium on Linux

    def _carousel(self):
        from booklover.ui.carousel_view import CarouselView
        v = CarouselView()
        v.resize(900, 500)
        v.set_books(BOOKS)
        v.show()
        QTest.qWait(50)
        v._overlay.setGeometry(v.rect())
        v._overlay.raise_()
        return v

    def test_carousel_single_click_selects_front(self):
        v = self._carousel()
        got = []
        v.bookSelected.connect(got.append)
        QTest.mouseClick(v._overlay, Qt.MouseButton.LeftButton,
                         pos=QPoint(450, 250))
        self.assertEqual(got, [1])  # angle 0 -> front card is first book

    def test_carousel_double_click_opens(self):
        v = self._carousel()
        selected, opened = [], []
        v.bookSelected.connect(selected.append)
        v.bookOpened.connect(opened.append)
        QTest.mouseClick(v._overlay, Qt.MouseButton.LeftButton,
                         pos=QPoint(450, 250))
        QTest.mouseClick(v._overlay, Qt.MouseButton.LeftButton,
                         pos=QPoint(450, 250))
        self.assertEqual(selected, [1])
        self.assertEqual(opened, [1])

    def test_carousel_drag_snaps_to_card(self):
        v = self._carousel()
        QTest.mousePress(v._overlay, Qt.MouseButton.LeftButton,
                         pos=QPoint(450, 250))
        QTest.mouseMove(v._overlay, QPoint(350, 250))
        QTest.mouseRelease(v._overlay, Qt.MouseButton.LeftButton,
                           pos=QPoint(350, 250))
        # Drag snaps to a whole book: fractional position is integral.
        self.assertAlmostEqual(v._pos, round(v._pos))
        self.assertEqual(v._center, round(v._pos) % len(BOOKS))

    def test_carousel_virtual_window_60k(self):
        from booklover.ui.carousel_view import CarouselView, window_indices
        v = CarouselView()
        v.resize(900, 500)
        books = [{"id": i + 1, "title": f"B{i}", "author": "A"}
                 for i in range(60000)]
        positions = []
        v.positionChanged.connect(lambda pos, total: positions.append((pos, total)))
        v.set_books(books)
        self.assertEqual(positions[-1], (1, 60000))
        self.assertEqual(len(window_indices(v._center, len(books))), 60)
        v.set_center_index(59999)
        self.assertEqual(positions[-1], (60000, 60000))
        got = []
        v.bookSelected.connect(got.append)
        v.show()
        QTest.qWait(50)
        v._overlay.setGeometry(v.rect())
        v._overlay.raise_()
        QTest.mouseClick(v._overlay, Qt.MouseButton.LeftButton,
                         pos=QPoint(450, 250))
        self.assertEqual(got, [60000])  # front card is the last book

    def _library(self):
        from booklover.ui import library_tab as lt
        with mock.patch.object(lt.LibraryTab, "refresh_library", lambda s: None):
            tab = lt.LibraryTab()
        tab._render_book_cover = lambda b: None
        tab.books = list(BOOKS)
        tab.tbl.setRowCount(len(BOOKS))
        for r, b in enumerate(BOOKS):
            item = QTableWidgetItem(b["title"])
            item.setData(Qt.ItemDataRole.UserRole, b)
            tab.tbl.setItem(r, 1, item)
        tab.resize(1100, 700)
        tab.show()
        QTest.qWait(50)
        return lt, tab

    def test_table_single_click_selects_row(self):
        lt, tab = self._library()
        tab.view_stack.setCurrentIndex(0)
        rect = tab.tbl.visualItemRect(tab.tbl.item(1, 1))
        QTest.mouseClick(tab.tbl.viewport(), Qt.MouseButton.LeftButton,
                         pos=rect.center())
        self.assertEqual(tab.current_selected_book["id"], 2)
        self.assertEqual(tab.tbl.currentRow(), 1)

    def test_tools_button_opens_dialog(self):
        lt, tab = self._library()
        from booklover import features_extra
        fake = mock.MagicMock()
        with mock.patch.object(features_extra, "ToolsDialog", fake):
            QTest.mouseClick(tab.btn_tools, Qt.MouseButton.LeftButton)
        fake.assert_called_once()
        fake.return_value.exec.assert_called_once()

    def test_edit_falls_back_to_carousel_book(self):
        lt, tab = self._library()
        tab.tbl.clearSelection()
        tab.current_selected_book = BOOKS[2]
        fake = mock.MagicMock()
        fake.return_value.exec.return_value = 0
        with mock.patch.object(lt, "EditBookDialog", fake):
            QTest.mouseClick(tab.btn_edit, Qt.MouseButton.LeftButton)
        self.assertEqual(fake.call_args[0][0]["id"], 3)

    def test_metadata_falls_back_to_carousel_book(self):
        lt, tab = self._library()
        tab.tbl.clearSelection()
        tab.current_selected_book = BOOKS[1]
        fake = mock.MagicMock()
        fake.return_value.exec.return_value = 0  # cancel at language step
        with mock.patch.object(lt, "LanguageSelectorDialog", fake):
            QTest.mouseClick(tab.btn_fetch_meta, Qt.MouseButton.LeftButton)
        fake.assert_called_once()  # reached language dialog => book resolved


if __name__ == "__main__":
    unittest.main()
