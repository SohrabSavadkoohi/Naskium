"""3D circle carousel: WebEngine for display only, native overlay for input.

Card clicks coming out of the embedded browser crashed Qt6Core (c0000409)
through every transport (navigation, QWebChannel, titleChanged), while
rotation inside the page was fine. So the page only renders; a transparent
native overlay widget takes all mouse/wheel input and emits the signals.

Virtual ring for a 60,000-volume library, original look: exactly 60 card
slots form the ring (step 6 degrees, radius 520px, 200x290 cards, blue
frame around the cover) exactly as the proven pre-virtual carousel. The
full filtered list may hold tens of thousands of books; slot s permanently
shows the book whose index is s (mod 60) nearest the center, so moving the
center by one book rewrites only the one entering slot. Rotation is driven
only by the user's wheel/drag through the container angle with a CSS
transition — no animation timer, nothing keeps spinning on its own.
Covers come per entering book through cover_loader (cached/embedded only).
"""
import html
import json
import time

from PyQt6.QtCore import QEvent, Qt, pyqtSignal
from PyQt6.QtWidgets import QWidget
from PyQt6.QtWebEngineWidgets import QWebEngineView

WINDOW_SIZE = 60
STEP_DEG = 360.0 / WINDOW_SIZE  # 6 degrees, original ring geometry
RADIUS_PX = 520


def front_index(angle, n):
    """Index of the card facing front at rotation angle (degrees)."""
    if n <= 0:
        return 0
    return round(-angle / (360.0 / n)) % n


def snapped_angle(angle, n):
    """Angle rounded to the nearest card step."""
    if n <= 0:
        return angle
    step = 360.0 / n
    return round(angle / step) * step


def _window_start(n, size):
    """Offset of the first window slot relative to the center book."""
    return -min(size // 2, n // 2)


def window_indices(center, n, size=WINDOW_SIZE):
    """Book indices shown around center, wrap-around, never duplicated.

    Always min(size, n) entries: at 60,000 books a constant 60 indices
    around center (mod n); below the window size every book once.
    """
    if n <= 0 or size <= 0:
        return []
    start = _window_start(n, size)
    count = min(size, n)
    return [(center + start + i) % n for i in range(count)]


class _Overlay(QWidget):
    def __init__(self, view):
        super().__init__(view)
        self._view = view
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._dragging = False
        self._last_x = 0
        self._moved = 0

    def wheelEvent(self, event):
        self._view.rotate_step(1 if event.angleDelta().y() > 0 else -1)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._moved = 0
            self._last_x = event.position().x()
            self._view.set_dragging(True)

    def mouseMoveEvent(self, event):
        if self._dragging:
            dx = event.position().x() - self._last_x
            self._last_x = event.position().x()
            self._moved += abs(dx)
            self._view.rotate_by(dx * 0.4)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self._dragging = False
        self._view.set_dragging(False)
        if self._moved > 6:
            self._view.snap()
            return
        self._view.card_clicked(event.position().x(), self.width())


class CarouselView(QWebEngineView):
    bookSelected = pyqtSignal(int)
    bookOpened = pyqtSignal(int)
    positionChanged = pyqtSignal(int, int)  # (center_index + 1, total)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self._books = []
        self._center = 0
        self._pos = 0.0  # fractional center position, in book units
        self._angle = 0.0  # degrees: -_pos * STEP_DEG
        self._last_click = (None, 0.0)
        self.cover_loader = None  # callable(book) -> data URI str or ""
        self._page_ready = False
        self._cover_cache = {}
        self._slot_book = [-1] * WINDOW_SIZE  # book index per slot (-1=unrendered)
        self._rendered_n = None
        self._overlay = _Overlay(self)
        self._overlay.show()
        self.loadFinished.connect(self._on_load_finished)
        self.installEventFilter(self)
        self.setHtml(self._html())

    def _on_load_finished(self, ok):
        self._page_ready = True
        self._slot_book = [-1] * WINDOW_SIZE
        self._overlay.setGeometry(self.rect())
        self._overlay.raise_()
        self._overlay.show()
        self._render_window()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize:
            self._overlay.setGeometry(self.rect())
            self._overlay.raise_()
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._overlay.setGeometry(self.rect())
        self._overlay.raise_()

    # -- input from overlay ---------------------------------------------
    def rotate_step(self, direction):
        # Historical sign: wheel up (direction=1) brought the previous
        # book to front. One notch = one book, immediately; the CSS
        # transition smooths it. No timer, no queued self-rotation.
        if not self._books:
            return
        self._pos = round(self._pos) - direction
        self._sync_from_pos()

    def _step(self):
        # Full ring step; small filtered lists spread around the circle
        # exactly as the original carousel did.
        return 360.0 / max(1, min(len(self._books), WINDOW_SIZE))

    def rotate_by(self, degrees):
        if not self._books:
            return
        self._pos -= degrees / self._step()
        self._sync_from_pos()

    def snap(self):
        if not self._books:
            return
        self._pos = float(round(self._pos))
        self._sync_from_pos()

    def set_dragging(self, dragging):
        if not self._page_ready:
            return
        transition = "none" if dragging else "transform .35s"
        self.page().runJavaScript(
            f"var c=document.getElementById('c');"
            f"if(c)c.style.transition='{transition}';")

    def _sync_from_pos(self):
        n = len(self._books)
        self._angle = -self._pos * self._step()
        center = round(self._pos) % n if n else 0
        changed = center != self._center
        self._center = center
        self._render_window()
        if changed:
            self.positionChanged.emit(center + 1 if n else 0, n)

    def card_clicked(self, x, width):
        # Front (center) card only, wherever the click lands — as before.
        if not self._books or width <= 0:
            return
        bid = self._books[self._center].get("id")
        if bid is None:
            return
        now = time.time()
        last_id, last_t = self._last_click
        if last_id == bid and now - last_t < 0.45:
            self._last_click = (None, 0.0)
            self.bookOpened.emit(int(bid))
        else:
            self._last_click = (bid, now)
            self.bookSelected.emit(int(bid))

    # -- data -------------------------------------------------------------
    def set_books(self, books):
        """Full filtered list, no cap; only the 60-slot ring is rendered."""
        self._books = list(books or [])
        self._center = 0
        self._pos = 0.0
        self._angle = 0.0
        self._cover_cache = {}
        self._slot_book = [-1] * WINDOW_SIZE
        self._rendered_n = None
        self._render_window()
        n = len(self._books)
        self.positionChanged.emit(1 if n else 0, n)
        self._overlay.setGeometry(self.rect())
        self._overlay.raise_()
        self._overlay.show()

    def set_center_index(self, index):
        n = len(self._books)
        if not n:
            return
        self._pos = float(index % n)
        self._sync_from_pos()

    # -- rendering --------------------------------------------------------
    def _card_inner(self, book):
        bid = book.get("id")
        cover = self._cover_cache.get(bid, "")
        if not cover and self.cover_loader is not None:
            try:
                cover = self.cover_loader(book) or ""
            except Exception:
                cover = ""
            if cover and bid is not None:
                if len(self._cover_cache) > 500:
                    self._cover_cache.clear()
                self._cover_cache[bid] = cover
        if not cover:
            cover = book.get("cover_data") or ""
        if cover:
            return (f'<img src="{html.escape(cover, quote=True)}" '
                    f'style="width:100%;height:100%;object-fit:cover;'
                    f'border-radius:6px">')
        title = html.escape(str(book.get("title") or ""))
        author = html.escape(str(book.get("author") or ""))
        return f'<div class="title">{title}</div><div class="author">{author}</div>'

    def _render_window(self):
        """Rewrite only slots whose book changed; always set the angle.

        Slot s shows book index i with i % WINDOW_SIZE == s inside the
        window around the center, so a one-book move changes one slot.
        For lists below the window size each book keeps its own slot and
        the ring angle follows the same 6-degree step.
        """
        if not self._page_ready:
            return
        n = len(self._books)
        wanted = [None] * WINDOW_SIZE
        for idx in window_indices(self._center, n):
            wanted[idx % WINDOW_SIZE] = idx
        changes = []
        for slot in range(WINDOW_SIZE):
            if wanted[slot] != self._slot_book[slot]:
                self._slot_book[slot] = wanted[slot]
                if wanted[slot] is None:
                    changes.append({"slot": slot, "html": "",
                                    "visible": False})
                else:
                    changes.append({
                        "slot": slot,
                        "html": self._card_inner(self._books[wanted[slot]]),
                        "visible": True})
        slot_angles = None
        if n != self._rendered_n:
            self._rendered_n = n
            step = self._step()
            slot_angles = [i * step for i in range(WINDOW_SIZE)]
        payload = json.dumps({"changes": changes, "angle": self._angle,
                              "empty": n == 0, "slot_angles": slot_angles})
        self.page().runJavaScript(f"window.__update({payload});")

    def _html(self):
        slots = "".join(
            f'<div class="item" id="slot{i}" '
            f'style="transform:rotateY({i * STEP_DEG}deg) '
            f'translateZ({RADIUS_PX}px)">'
            f'<div class="cover"></div></div>'
            for i in range(WINDOW_SIZE))
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
        body{{margin:0;background:#0b1329;overflow:hidden;font-family:Vazirmatn,Tahoma,sans-serif}}
        .scene{{width:100vw;height:100vh;perspective:1400px;display:flex;align-items:center;justify-content:center}}
        .carousel{{width:200px;height:290px;position:relative;transform-style:preserve-3d;transition:transform .35s}}
        .item{{position:absolute;width:200px;height:290px;left:0;top:0}}
        .cover{{width:100%;height:100%;box-sizing:border-box;padding:18px;border-radius:8px;
                background:linear-gradient(160deg,#1e3a8a,#1d4ed8 55%,#0f172a);
                border:2px solid #38bdf8;box-shadow:0 18px 40px rgba(0,0,0,.65);
                display:flex;flex-direction:column;justify-content:space-between}}
        .title{{color:#f8fafc;font-size:16px;font-weight:bold;text-align:center;line-height:1.7}}
        .author{{color:#bfdbfe;font-size:12px;text-align:center}}
        .empty{{color:#94a3b8;font-size:20px;display:none}}
        </style></head><body><div class="scene"><div class="carousel" id="c">{slots}</div>
        <div class="empty" id="empty">—</div></div>
        <script>
        window.__update = function(p) {{
          var c = document.getElementById('c');
          c.style.transform = 'rotateY(' + p.angle + 'deg)';
          document.getElementById('empty').style.display = p.empty ? 'block' : 'none';
          if (p.slot_angles) {{
            for (var i = 0; i < p.slot_angles.length; i++) {{
              var se = document.getElementById('slot' + i);
              if (se) se.style.transform = 'rotateY(' + p.slot_angles[i] +
                'deg) translateZ({RADIUS_PX}px)';
            }}
          }}
          for (var k = 0; k < p.changes.length; k++) {{
            var ch = p.changes[k];
            var el = document.getElementById('slot' + ch.slot);
            if (!el) continue;
            el.style.display = ch.visible ? 'block' : 'none';
            if (ch.visible) el.firstChild.innerHTML = ch.html;
          }}
        }};
        </script></body></html>"""
