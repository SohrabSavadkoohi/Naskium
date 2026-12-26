"""Document Page Renderer with Oxna-Grade Crisp High-DPI Rendering,
Exact Character/Word Flow Selection (from start to middle of line),
Continuous Scroll, Area Snapshot, Underlines, and Page Manipulations.
"""
import os
import pathlib
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

import fitz  # PyMuPDF
from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (QBrush, QColor, QFont, QImage, QPainter, QPainterPath,
                         QPen, QPixmap)
from PyQt6.QtWidgets import (QAbstractScrollArea, QApplication, QLabel, QMenu, QMessageBox,
                             QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from ..core.common_paths import get_images_dir
from ..normalization import fix_reversed_arabic_text


def detect_direction(text: str) -> str:
    """Return 'rtl' if majority of characters are Arabic/Hebrew/Persian, else 'ltr'."""
    rtl_count = 0
    ltr_count = 0
    for ch in text[:1500]:
        bidi = unicodedata.bidirectional(ch)
        if bidi in ("R", "AL"):
            rtl_count += 1
        elif bidi in ("L",):
            ltr_count += 1
    return "rtl" if rtl_count > ltr_count else "ltr"


def merge_words_into_line_rects(words: List[Tuple], scale: float) -> List[QRect]:
    """Merge adjacent selected words on the same line into seamless, continuous line-level rectangles covering spaces (Requirement 3)."""
    if not words:
        return []

    lines: Dict[Tuple[int, int], List[Tuple]] = {}
    for w in words:
        key = (w[5] if len(w) > 5 else 0, w[6] if len(w) > 6 else 0)
        lines.setdefault(key, []).append(w)

    line_rects = []
    for line_words in lines.values():
        min_x0 = min(w[0] for w in line_words)
        max_x1 = max(w[2] for w in line_words)
        min_y0 = min(w[1] for w in line_words)
        max_y1 = max(w[3] for w in line_words)

        rx = int(min_x0 * scale)
        ry = int(min_y0 * scale)
        rw = max(4, int((max_x1 - min_x0) * scale))
        rh = max(4, int((max_y1 - min_y0) * scale))
        line_rects.append(QRect(rx, ry, rw, rh))

    return line_rects


class InteractivePdfCanvas(QWidget):
    """High-DPI Interactive PDF canvas with fluent linear word flow selection, pins, and area snapshot."""

    textSelected = pyqtSignal(str, QPoint)          # (selected_text, global_point)
    contextMenuRequested = pyqtSignal(str, QPoint)  # (selected_text, global_point)
    areaSnapshotCaptured = pyqtSignal(QPixmap)      # Emitted when area snapshot is drawn
    pinClicked = pyqtSignal(dict)                   # (pin_dict when badge is clicked)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pixmap: Optional[QPixmap] = None
        self.words: List[Tuple] = []  # [(x0, y0, x1, y1, word, b_no, l_no, w_no)]
        self.display_scale: float = 1.35
        self.selected_words: List[Tuple] = []
        self.is_dragging: bool = False
        self.press_pos: Optional[QPoint] = None
        self.current_pos: Optional[QPoint] = None
        self.selected_text: str = ""
        self.crop_mode: bool = False
        self.crop_rect: Optional[QRect] = None
        self.search_rects: List[QRect] = []
        self.pins: List[Dict[str, Any]] = []
        self.dragging_pin: Optional[Dict[str, Any]] = None
        self.drag_offset: Optional[QPoint] = None
        self.pin_has_dragged: bool = False

        # Phase 2 Features: Traditional Marginalia & Reading Ruler
        self.show_marginalia: bool = True
        self.ruler_active: bool = False
        self.ruler_y: int = 150

        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        # Requirement 1: Book canvas is ALWAYS pure white with crisp black text
        self.setStyleSheet("background-color: #ffffff; color: #111827; border: 1px solid #cbd5e1; border-radius: 4px;")

    def add_pin(self, pin_dict: Dict[str, Any]):
        """Add visible highlight, underline, comment or note pin (Requirement 4)."""
        self.pins.append(pin_dict)
        self.update()

    def pop_last_pin(self) -> Optional[Dict[str, Any]]:
        """Undo last added pin (Requirement 5)."""
        if self.pins:
            p = self.pins.pop()
            self.update()
            return p
        return None

    def clear_pins(self):
        self.pins = []
        self.update()

    def set_crop_mode(self, enabled: bool):
        self.crop_mode = enabled
        self.setCursor(Qt.CursorShape.CrossCursor if enabled else Qt.CursorShape.ArrowCursor)
        self.clear_selection()

    def set_page_data(self, pixmap: QPixmap, words: List[Tuple], display_scale: float, search_rects: Optional[List[QRect]] = None):
        self.pixmap = pixmap
        self.words = sorted(words, key=lambda w: (w[5], w[6], w[7]))
        self.display_scale = display_scale
        self.search_rects = search_rects or []
        self.selected_words = []
        self.selected_text = ""
        self.crop_rect = None
        self.setFixedSize(int(self.pixmap.width() / 2), int(self.pixmap.height() / 2))
        self.update()

    def clear_selection(self):
        self.selected_words = []
        self.selected_text = ""
        self.crop_rect = None
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        if self.pixmap and not self.pixmap.isNull():
            painter.drawPixmap(self.rect(), self.pixmap)
        else:
            painter.fillRect(self.rect(), QColor("#ffffff"))
            painter.setPen(QColor("#cbd5e1"))
            painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
            painter.setPen(QColor("#94a3b8"))
            f = painter.font()
            f.setPointSize(12)
            f.setBold(True)
            painter.setFont(f)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, f"{getattr(self, 'page_num', '')}")

        # Draw non-destructive transient search highlights (Task 1)
        if self.search_rects:
            painter.setBrush(QBrush(QColor(250, 204, 21, 130)))
            painter.setPen(QPen(QColor(202, 138, 4), 1))
            for sr in self.search_rects:
                painter.drawRoundedRect(sr, 2, 2)

        # Draw saved pins (Requirement 4: highlights, underlines, badges)
        for pin in self.pins:
            ptype = pin.get("type")
            rects = pin.get("rects", [])
            color_hex = pin.get("color", "#fef08a")

            if ptype == "highlight":
                c = QColor(color_hex)
                c.setAlpha(130)
                painter.setBrush(QBrush(c))
                painter.setPen(Qt.PenStyle.NoPen)
                for r in rects:
                    painter.drawRoundedRect(r, 2, 2)
            elif ptype == "underline":
                pen = QPen(QColor(239, 68, 68), 2)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                for r in rects:
                    painter.drawLine(int(r.x()), int(r.bottom()), int(r.right()), int(r.bottom()))
            elif ptype in ("comment", "note", "annotation"):
                badge_rect = pin.get("badge_rect")
                if badge_rect:
                    badge_letter = "C" if ptype == "comment" else ("N" if ptype == "note" else "A")
                    painter.setBrush(QBrush(QColor(15, 23, 42, 240)))
                    painter.setPen(QPen(QColor(56, 189, 248), 1))
                    painter.drawRoundedRect(badge_rect, 4, 4)
                    painter.setFont(QFont("Vazirmatn", 9, QFont.Weight.Bold))
                    painter.setPen(QColor("#38bdf8"))
                    painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, badge_letter)

        # Phase 2: Traditional Marginalia (هامش سنتی)
        if self.show_marginalia:
            for pin in self.pins:
                user_note = pin.get("user_note")
                badge_rect = pin.get("badge_rect")
                if user_note and badge_rect:
                    margin_x = min(self.width() - 150, max(badge_rect.right() + 15, int(self.width() * 0.78)))
                    margin_y = badge_rect.top() - 6
                    note_rect = QRect(margin_x, margin_y, 140, 50)

                    pen_link = QPen(QColor(56, 189, 248, 140), 1, Qt.PenStyle.DashLine)
                    painter.setPen(pen_link)
                    painter.drawLine(badge_rect.right(), badge_rect.center().y(), margin_x, note_rect.center().y())

                    painter.setPen(QPen(QColor(56, 189, 248, 160), 1))
                    painter.setBrush(QBrush(QColor(15, 23, 42, 220)))
                    painter.drawRoundedRect(note_rect, 4, 4)

                    painter.setPen(QColor("#f8fafc"))
                    painter.setFont(QFont("Vazirmatn", 9))
                    clean_note = user_note[:45] + ("…" if len(user_note) > 45 else "")
                    painter.drawText(note_rect.adjusted(6, 4, -6, -4), Qt.TextFlag.TextWordWrap, clean_note)

        # Phase 2: Visual Reading Ruler & Focus Dimmer (خط‌کش مطالعه)
        if self.ruler_active:
            ry = self.ruler_y
            r_height = 36
            if ry - r_height // 2 > 0:
                painter.fillRect(QRect(0, 0, self.width(), max(0, ry - r_height // 2)), QColor(0, 0, 0, 75))
            if ry + r_height // 2 < self.height():
                painter.fillRect(QRect(0, ry + r_height // 2, self.width(), self.height() - (ry + r_height // 2)), QColor(0, 0, 0, 75))
            ruler_rect = QRect(0, max(0, ry - r_height // 2), self.width(), r_height)
            painter.setPen(QPen(QColor(56, 189, 248, 200), 1))
            painter.setBrush(QBrush(QColor(56, 189, 248, 25)))
            painter.drawRect(ruler_rect)

        # Draw smooth line-based text selection highlights (Oxna-style)
        if self.selected_words and not self.crop_mode:
            painter.setBrush(QBrush(QColor(59, 130, 246, 110)))
            painter.setPen(Qt.PenStyle.NoPen)

            lines: Dict[Tuple[int, int], List[Tuple]] = {}
            for w in self.selected_words:
                lines.setdefault((w[5], w[6]), []).append(w)

            scale = self.display_scale
            for l_words in lines.values():
                x_min = min(w[0] for w in l_words) * scale
                x_max = max(w[2] for w in l_words) * scale
                y_min = min(w[1] for w in l_words) * scale
                y_max = max(w[3] for w in l_words) * scale
                painter.drawRoundedRect(QRectF(x_min - 1, y_min - 1, x_max - x_min + 2, y_max - y_min + 2), 2, 2)

        # Draw Crop Snapshot Rectangle
        if self.crop_mode and self.crop_rect:
            pen = QPen(QColor(239, 68, 68), 2, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(QBrush(QColor(239, 68, 68, 30)))
            painter.drawRect(self.crop_rect)

    def _find_nearest_word_index(self, pt: QPoint) -> Optional[int]:
        """Find the word at or immediately adjacent to point (Requirement 17: no margin clicks)."""
        if not self.words:
            return None
        scale = self.display_scale
        x = pt.x() / scale
        y = pt.y() / scale

        # 1. Direct bounding box hit
        for idx, w in enumerate(self.words):
            if w[0] <= x <= w[2] and w[1] <= y <= w[3]:
                return idx

        # 2. Strict proximity (within 6px horizontally and 3px vertically)
        for idx, w in enumerate(self.words):
            if (w[0] - 6) <= x <= (w[2] + 6) and (w[1] - 3) <= y <= (w[3] + 3):
                return idx

        # 3. If in margins or empty space, return None to avoid selecting words!
        return None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            # Check if clicked on a pin badge -> prepare for drag or click (Requirement 2)
            for pin in reversed(self.pins):
                b_rect = pin.get("badge_rect")
                if b_rect and b_rect.contains(event.pos()):
                    self.dragging_pin = pin
                    self.drag_offset = event.pos() - b_rect.topLeft()
                    self.press_pos = event.pos()
                    self.pin_has_dragged = False
                    event.accept()
                    return

            self.is_dragging = True
            self.press_pos = event.pos()
            self.current_pos = event.pos()

            if self.crop_mode:
                self.crop_rect = QRect(self.press_pos, self.current_pos)
                self.update()
                return

            idx = self._find_nearest_word_index(event.pos())
            if idx is not None:
                self.selected_words = [self.words[idx]]
                self.selected_text = self.words[idx][4]
            else:
                self.selected_words = []
                self.selected_text = ""
                self.is_dragging = False
            self.update()

        elif event.button() == Qt.MouseButton.RightButton:
            if not self.selected_text and self.words and not self.crop_mode:
                idx = self._find_nearest_word_index(event.pos())
                if idx is not None:
                    self.selected_words = [self.words[idx]]
                    self.selected_text = self.words[idx][4]
                    self.update()

            if self.selected_text:
                self.contextMenuRequested.emit(self.selected_text, event.globalPosition().toPoint())
            event.accept()

    def contextMenuEvent(self, event):
        event.accept()  # Suppress generic system context menu (Requirement 2)

    def mouseMoveEvent(self, event):
        # Draggable pin badge movement (Requirement 2)
        if self.dragging_pin and self.drag_offset and self.press_pos:
            diff = event.pos() - self.press_pos
            if diff.manhattanLength() > 4:
                self.pin_has_dragged = True
            new_pos = event.pos() - self.drag_offset
            self.dragging_pin["badge_rect"].moveTo(new_pos)
            self.update()
            return

        if self.ruler_active:
            self.ruler_y = event.pos().y()
            self.update()

        # Footnote & Reference Hover Tooltip (Requirement 6 & 12)
        if self.words and not self.is_dragging and not self.crop_mode:
            idx = self._find_nearest_word_index(event.pos())
            if idx is not None:
                w_str = self.words[idx][4].strip()
                import re
                clean_num = re.sub(r'[^\d\*٠-٩۰-۹]', '', w_str)
                if clean_num:
                    scale = self.display_scale
                    foot_words = [w[4] for w in self.words if w[1] > (self.height() / scale) * 0.70]
                    fn_found = ""
                    for j, fw in enumerate(foot_words):
                        if clean_num in fw and j < len(foot_words) - 1:
                            fn_found = " ".join(foot_words[j: j + 35])
                            break
                    fn_preview = fn_found or (" ".join(foot_words[:35]) if foot_words else f"ارجاع / پانوشت {w_str}")
                    from PyQt6.QtWidgets import QToolTip
                    QToolTip.showText(event.globalPosition().toPoint(), f"<div style='max-width:380px; font-family: Vazirmatn; line-height: 1.6; font-size:12px;'><b>پانوشت {w_str}:</b><br>{fn_preview}</div>", self)

        if self.is_dragging and self.press_pos:
            self.current_pos = event.pos()

            if self.crop_mode:
                self.crop_rect = QRect(self.press_pos, self.current_pos).normalized()
                self.update()
                return

            if self.words:
                start_idx = self._find_nearest_word_index(self.press_pos)
                end_idx = self._find_nearest_word_index(self.current_pos)

                if start_idx is not None and end_idx is not None:
                    i0 = min(start_idx, end_idx)
                    i1 = max(start_idx, end_idx)
                    self.selected_words = self.words[i0 : i1 + 1]
                    raw_text = " ".join(w[4] for w in self.selected_words)
                    self.selected_text = fix_reversed_arabic_text(raw_text)
                    self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            # If dragging a pin badge ended
            if self.dragging_pin:
                pin = self.dragging_pin
                self.dragging_pin = None
                self.drag_offset = None
                if not self.pin_has_dragged:
                    # Regular click -> open note/comment dialog! (Requirement 1 & 2)
                    self.pinClicked.emit(pin)
                self.pin_has_dragged = False
                self.update()
                event.accept()
                return

            self.is_dragging = False

            if self.crop_mode and self.crop_rect and self.pixmap:
                r = self.crop_rect
                scaled_rect = QRect(r.x() * 2, r.y() * 2, r.width() * 2, r.height() * 2)
                cropped = self.pixmap.copy(scaled_rect)
                self.crop_mode = False
                self.setCursor(Qt.CursorShape.ArrowCursor)
                self.crop_rect = None
                self.update()
                if not cropped.isNull():
                    self.areaSnapshotCaptured.emit(cropped)
                return

            self.update()
            if self.selected_text and len(self.selected_text.strip()) > 1:
                clean_text = fix_reversed_arabic_text(self.selected_text.strip())
                self.textSelected.emit(clean_text, event.globalPosition().toPoint())

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_R:
            self.ruler_active = not self.ruler_active
            self.update()
            event.accept()
            return
        elif event.key() == Qt.Key.Key_M:
            self.show_marginalia = not self.show_marginalia
            self.update()
            event.accept()
            return
        super().keyPressEvent(event)


class DocumentModel:
    """Encapsulates document data, total pages, TOC, annotations, and page modifications."""

    def __init__(self, file_path: str):
        self.file_path = str(pathlib.Path(file_path).resolve())
        self.doc = fitz.open(self.file_path)
        self.page_count = len(self.doc)

        sample_text = ""
        for i in range(min(4, self.page_count)):
            sample_text += self.doc[i].get_text()[:400]
        self.direction = detect_direction(sample_text)

    @property
    def title(self) -> str:
        meta = self.doc.metadata or {}
        return meta.get("title") or pathlib.Path(self.file_path).stem

    @property
    def author(self) -> str:
        meta = self.doc.metadata or {}
        return meta.get("author") or ""

    def get_toc(self) -> List[Tuple[int, str, int]]:
        toc = self.doc.get_toc()
        return [(item[0], item[1], item[2]) for item in toc if len(item) >= 3]

    def get_page_rect(self, page_num: int) -> fitz.Rect:
        if 1 <= page_num <= self.page_count:
            return self.doc[page_num - 1].rect
        return fitz.Rect(0, 0, 595, 842)

    def render_page(
        self,
        page_num: int,
        zoom: float = 1.35,
        highlight_text: Optional[str] = None,
        highlight_color: Tuple[int, int, int] = (250, 204, 21),
    ) -> Tuple[QPixmap, List[Tuple], List[QRect]]:
        if not 1 <= page_num <= self.page_count:
            raise ValueError(f"Page {page_num} out of bounds")

        page = self.doc[page_num - 1]
        render_matrix = fitz.Matrix(zoom * 2.0, zoom * 2.0)
        words = page.get_text("words")

        search_rects: List[QRect] = []
        if highlight_text:
            instances = page.search_for(highlight_text)
            if not instances:
                for w in highlight_text.split()[:3]:
                    if len(w) >= 3:
                        instances.extend(page.search_for(w))
            for inst in instances:
                # Non-destructive: convert PDF point coordinates to canvas zoom pixels
                rx = int(inst.x0 * zoom)
                ry = int(inst.y0 * zoom)
                rw = max(4, int((inst.x1 - inst.x0) * zoom))
                rh = max(4, int((inst.y1 - inst.y0) * zoom))
                search_rects.append(QRect(rx, ry, rw, rh))

        pix = page.get_pixmap(matrix=render_matrix, alpha=False)
        img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888)
        return QPixmap.fromImage(img), words, search_rects

    def add_underline(self, page_num: int, text: str):
        """Add red underline annotation (Oxna style - Requirement 18)."""
        if not 1 <= page_num <= self.page_count:
            return
        page = self.doc[page_num - 1]
        instances = page.search_for(text)
        if not instances and len(text.split()) > 1:
            for w in text.split():
                if len(w) >= 3:
                    instances.extend(page.search_for(w))
        for inst in instances:
            annot = page.add_underline_annot(inst)
            annot.set_colors(stroke=[0.9, 0.2, 0.2])
            annot.update()

    def add_text_comment_annot(self, page_num: int, point: Tuple[float, float], text: str):
        """Add sticky note / comment annotation to PDF."""
        if not 1 <= page_num <= self.page_count:
            return
        page = self.doc[page_num - 1]
        annot = page.add_text_annot(point, text)
        annot.update()

    # ── Page Manipulation Actions (Requirement 15) ──
    def rotate_page(self, page_num: int, angle: int = 90):
        if 1 <= page_num <= self.page_count:
            page = self.doc[page_num - 1]
            page.set_rotation((page.rotation + angle) % 360)

    def delete_page(self, page_num: int):
        if 1 <= page_num <= self.page_count and self.page_count > 1:
            self.doc.delete_page(page_num - 1)
            self.page_count = len(self.doc)

    def duplicate_page(self, page_num: int):
        if 1 <= page_num <= self.page_count:
            page = self.doc[page_num - 1]
            self.doc.insert_pdf(self.doc, from_page=page_num - 1, to_page=page_num - 1, start_at=page_num)
            self.page_count = len(self.doc)

    def insert_blank_page(self, after_page: int):
        self.doc.new_page(pno=after_page)
        self.page_count = len(self.doc)

    def replace_page(self, page_num: int, source_pdf_path: str):
        if 1 <= page_num <= self.page_count and pathlib.Path(source_pdf_path).is_file():
            src = fitz.open(source_pdf_path)
            if len(src) > 0:
                self.doc.delete_page(page_num - 1)
                self.doc.insert_pdf(src, from_page=0, to_page=0, start_at=page_num - 1)
            src.close()
            self.page_count = len(self.doc)

    def save(self, destination_path: Optional[str] = None) -> bool:
        """Save PDF document with all annotations and modifications."""
        try:
            target = destination_path or self.file_path
            self.doc.save(target, incremental=False, deflate=True)
            return True
        except Exception:
            try:
                # If direct overwrite is locked, save to temp then replace
                tmp = str(pathlib.Path(target).with_suffix(".tmp.pdf"))
                self.doc.save(tmp, deflate=True)
                os.replace(tmp, target)
                return True
            except Exception:
                return False

    def extract_text(self, page_num: int) -> str:
        if not 1 <= page_num <= self.page_count:
            return ""
        raw = self.doc[page_num - 1].get_text()
        return fix_reversed_arabic_text(raw)

    def close(self):
        if self.doc:
            self.doc.close()


class CanvasProxy:
    """Lightweight compatibility proxy for InteractivePdfCanvas properties used across ReaderTab."""

    def __init__(self, viewer: "ScrollablePageViewer"):
        self._viewer = viewer
        self.pinClicked = viewer.pinClicked

    def __getattr__(self, name):
        return getattr(self._viewer, name)

    def __setattr__(self, name, value):
        if name in ("_viewer", "pinClicked"):
            object.__setattr__(self, name, value)
        elif hasattr(type(self), name) and isinstance(getattr(type(self), name), property):
            object.__setattr__(self, name, value)
        else:
            setattr(self._viewer, name, value)

    @property
    def pins(self) -> List[Dict[str, Any]]:
        return self._viewer.pins

    @pins.setter
    def pins(self, val: List[Dict[str, Any]]):
        self._viewer.pins = val
        self._viewer.viewport().update()

    def add_pin(self, pin: Dict[str, Any]):
        if "page_num" not in pin:
            pin["page_num"] = self._viewer.current_page
        self._viewer.pins.append(pin)
        self._viewer.viewport().update()

    def pop_last_pin(self) -> Optional[Dict[str, Any]]:
        if self._viewer.pins:
            p = self._viewer.pins.pop()
            self._viewer.viewport().update()
            return p
        return None

    def clear_pins(self):
        self._viewer.pins.clear()
        self._viewer.viewport().update()

    def clear_selection(self):
        self._viewer.selected_words = []
        self._viewer.selected_text = ""
        self._viewer.crop_rect = None
        self._viewer.viewport().update()

    def set_crop_mode(self, enabled: bool):
        self._viewer.crop_mode = enabled
        self._viewer.viewport().setCursor(Qt.CursorShape.CrossCursor if enabled else Qt.CursorShape.ArrowCursor)
        self.clear_selection()

    @property
    def selected_words(self) -> List[Tuple]:
        return self._viewer.selected_words

    @property
    def display_scale(self) -> float:
        return self._viewer.zoom

    @property
    def pixmap(self) -> Optional[QPixmap]:
        pix, _, _ = self._viewer._get_page_render(self._viewer.current_page)
        return pix

    @pixmap.setter
    def pixmap(self, val):
        pass

    def width(self) -> int:
        idx = self._viewer.current_page - 1
        if 0 <= idx < len(self._viewer.page_widths):
            return self._viewer.page_widths[idx]
        return 600

    def height(self) -> int:
        idx = self._viewer.current_page - 1
        if 0 <= idx < len(self._viewer.page_heights):
            return self._viewer.page_heights[idx]
        return 800

    def setStyleSheet(self, style: str):
        pass

    def update(self):
        self._viewer.viewport().update()


class ScrollablePageViewer(QAbstractScrollArea):
    """True High-Performance Virtualized Continuous Document Reader.
    Renders documents of any length (800+ pages) smoothly at 60 FPS with zero widget bloat,
    instantaneous page jumping, exact start/end positioning, and rock-solid memory management.
    """

    pageScrolled = pyqtSignal(int)
    textSelected = pyqtSignal(str, QPoint)
    contextMenuRequested = pyqtSignal(str, QPoint)
    areaSnapshotCaptured = pyqtSignal(QPixmap)
    pinClicked = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.doc: Optional[DocumentModel] = None
        self.current_page: int = 1
        self.zoom: float = 1.35
        self.active_highlight: Optional[str] = None
        self.direction: str = "rtl"

        self.crop_mode: bool = False
        self.crop_rect: Optional[QRect] = None
        self.is_dragging: bool = False
        self.press_pos: Optional[QPoint] = None
        self.current_pos: Optional[QPoint] = None
        self.selecting_page: Optional[int] = None
        self.selected_words: List[Tuple] = []
        self.selected_text: str = ""

        self.pins: List[Dict[str, Any]] = []
        self.dragging_pin: Optional[Dict[str, Any]] = None
        self.drag_offset: Optional[QPoint] = None
        self.pin_has_dragged: bool = False

        self.show_marginalia: bool = True
        self.ruler_active: bool = False
        self.ruler_y: int = 150

        # Precomputed geometric layout arrays (0-based page index)
        self.page_rects: List[fitz.Rect] = []
        self.page_heights: List[int] = []
        self.page_widths: List[int] = []
        self.page_tops: List[int] = []
        self.total_doc_height: int = 0
        self.max_page_width: int = 0

        # Memory bounded page render cache: {page_num: (pixmap, words, search_rects)}
        self.page_cache: Dict[int, Tuple[QPixmap, List[Tuple], List[QRect]]] = {}
        self._canvas_proxy = CanvasProxy(self)

        self.viewport().setMouseTracking(True)
        self.viewport().setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet("background-color: #1e2430; border: none;")

        self.verticalScrollBar().valueChanged.connect(self._on_scroll_changed)
        self.horizontalScrollBar().valueChanged.connect(lambda v: self.viewport().update())

    @property
    def canvas(self) -> CanvasProxy:
        return self._canvas_proxy

    def set_direction(self, direction: str):
        """Set page layout alignment: 'rtl' aligns pages to the right; 'ltr' aligns to the left."""
        self.direction = direction
        layout_dir = Qt.LayoutDirection.RightToLeft if direction == "rtl" else Qt.LayoutDirection.LeftToRight
        self.setLayoutDirection(layout_dir)
        self.viewport().setLayoutDirection(layout_dir)
        self._update_scrollbars()
        self.viewport().update()

    def set_crop_mode(self, enabled: bool):
        self.crop_mode = enabled
        self.viewport().setCursor(Qt.CursorShape.CrossCursor if enabled else Qt.CursorShape.ArrowCursor)
        self.clear_selection()

    def clear_selection(self):
        self.selected_words = []
        self.selected_text = ""
        self.crop_rect = None
        self.selecting_page = None
        self.viewport().update()

    def clear_pins(self):
        self.pins.clear()
        self.viewport().update()

    def _recompute_geometry(self):
        if not self.doc:
            return
        self.page_rects = [self.doc.get_page_rect(p) for p in range(1, self.doc.page_count + 1)]
        self.page_heights = [max(100, int(r.height * self.zoom)) for r in self.page_rects]
        self.page_widths = [max(100, int(r.width * self.zoom)) for r in self.page_rects]
        self.max_page_width = max(self.page_widths) if self.page_widths else 600

        self.page_tops = []
        accum = 14
        for h in self.page_heights:
            self.page_tops.append(accum)
            accum += h + 14
        self.total_doc_height = accum

        self._update_scrollbars()

    def _update_scrollbars(self):
        vw = max(100, self.viewport().width())
        vh = max(100, self.viewport().height())
        max_y = max(0, self.total_doc_height - vh)
        max_x = max(0, self.max_page_width + 48 - vw)

        self.verticalScrollBar().setRange(0, max_y)
        self.verticalScrollBar().setPageStep(vh)
        self.verticalScrollBar().setSingleStep(40)

        self.horizontalScrollBar().setRange(0, max_x)
        self.horizontalScrollBar().setPageStep(vw)
        self.horizontalScrollBar().setSingleStep(40)

    def load_document(self, file_path: str, initial_page: int = 1, highlight_text: Optional[str] = None):
        if self.doc:
            self.doc.close()
        self.doc = DocumentModel(file_path)
        self.page_cache.clear()
        self.pins.clear()
        self.clear_selection()
        self.active_highlight = highlight_text

        self._recompute_geometry()
        self.goto_page(initial_page)

    def goto_page(self, page_num: int, highlight_text: Optional[str] = None):
        if not self.doc or not self.page_tops:
            return
        self.current_page = max(1, min(page_num, self.doc.page_count))
        if highlight_text is not None:
            self.active_highlight = highlight_text

        idx = self.current_page - 1
        max_scroll = self.verticalScrollBar().maximum()

        if self.current_page == 1:
            target_y = 0  # Absolute top of first page (Requirement 1)
        elif self.current_page == self.doc.page_count:
            target_y = max_scroll  # Clean end of document (Requirement 1)
        else:
            target_y = max(0, self.page_tops[idx] - 14)
            target_y = min(target_y, max_scroll)

        self.verticalScrollBar().setValue(target_y)
        self.viewport().update()
        self.pageScrolled.emit(self.current_page)

    def next_page(self):
        if self.doc and self.current_page < self.doc.page_count:
            self.goto_page(self.current_page + 1)

    def prev_page(self):
        if self.doc and self.current_page > 1:
            self.goto_page(self.current_page - 1)

    def set_zoom(self, z: float):
        self.zoom = max(0.4, min(z, 3.5))
        if not self.doc:
            return
        curr_p = self.current_page
        self.page_cache.clear()
        self._recompute_geometry()
        self.goto_page(curr_p)

    def zoom_in(self):
        self.set_zoom(self.zoom + 0.15)

    def zoom_out(self):
        self.set_zoom(self.zoom - 0.15)

    def fit_width(self):
        if not self.doc or not self.page_rects:
            return
        vw = self.viewport().width() - 48
        if vw > 150:
            idx = max(0, min(self.current_page - 1, len(self.page_rects) - 1))
            r = self.page_rects[idx]
            if r.width > 50:
                self.set_zoom(max(0.4, min(vw / r.width, 3.2)))

    def fit_height(self):
        if not self.doc or not self.page_rects:
            return
        vh = self.viewport().height() - 48
        if vh > 150:
            idx = max(0, min(self.current_page - 1, len(self.page_rects) - 1))
            r = self.page_rects[idx]
            if r.height > 50:
                self.set_zoom(max(0.4, min(vh / r.height, 3.2)))

    def _render(self):
        self.viewport().update()

    def _on_scroll_changed(self, val: int):
        self.viewport().update()
        curr = self._get_center_page()
        if curr != self.current_page:
            self.current_page = curr
            self.pageScrolled.emit(self.current_page)

    def _get_center_page(self) -> int:
        if not self.doc or not self.page_tops:
            return 1
        scroll_y = self.verticalScrollBar().value()
        mid_y = scroll_y + (self.viewport().height() // 2)
        import bisect
        idx = bisect.bisect_right(self.page_tops, mid_y) - 1
        return max(1, min(idx + 1, self.doc.page_count))

    def _get_visible_page_indices(self) -> List[int]:
        if not self.doc or not self.page_tops:
            return []
        scroll_y = self.verticalScrollBar().value()
        vh = self.viewport().height()
        view_top = scroll_y - 400
        view_bottom = scroll_y + vh + 400

        visible = []
        import bisect
        start_idx = max(0, bisect.bisect_right(self.page_tops, view_top) - 1)
        for i in range(start_idx, len(self.page_tops)):
            top = self.page_tops[i]
            bottom = top + self.page_heights[i]
            if top <= view_bottom and bottom >= view_top:
                visible.append(i)
            elif top > view_bottom:
                break
        return visible

    def _get_page_render(self, page_num: int) -> Tuple[Optional[QPixmap], List[Tuple], List[QRect]]:
        if not self.doc or not (1 <= page_num <= self.doc.page_count):
            return None, [], []
        if page_num in self.page_cache:
            return self.page_cache[page_num]
        try:
            pix, words, search_rects = self.doc.render_page(
                page_num, zoom=self.zoom, highlight_text=self.active_highlight
            )
            self.page_cache[page_num] = (pix, words, search_rects)
            # Memory safeguard: evict distant pages if cache exceeds 14 items
            if len(self.page_cache) > 14:
                curr = self.current_page
                furthest = sorted(self.page_cache.keys(), key=lambda p: abs(p - curr), reverse=True)
                for p in furthest[8:]:
                    del self.page_cache[p]
            return pix, words, search_rects
        except Exception:
            return None, [], []

    def get_page_geometry(self, page_num: int) -> QRect:
        if not self.doc or not (1 <= page_num <= len(self.page_tops)):
            return QRect(0, 0, 0, 0)
        idx = page_num - 1
        pw = self.page_widths[idx]
        ph = self.page_heights[idx]
        scroll_y = self.verticalScrollBar().value()
        scroll_x = self.horizontalScrollBar().value()
        vw = self.viewport().width()
        py = self.page_tops[idx] - scroll_y

        if vw > pw + 40:
            px = max(20, (vw - pw) // 2)
        else:
            if self.direction == "rtl":
                px = (vw - pw - 20) + scroll_x
            else:
                px = 20 - scroll_x

        return QRect(px, py, pw, ph)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_scrollbars()
        self.viewport().update()

    def scrollContentsBy(self, dx: int, dy: int):
        self.viewport().update()
        curr = self._get_center_page()
        if curr != self.current_page:
            self.current_page = curr
            self.pageScrolled.emit(self.current_page)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta > 0:
                self.zoom_in()
            elif delta < 0:
                self.zoom_out()
            event.accept()
        else:
            super().wheelEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key.Key_PageDown, Qt.Key.Key_Down):
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() + 80)
            event.accept()
        elif key in (Qt.Key.Key_PageUp, Qt.Key.Key_Up):
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - 80)
            event.accept()
        elif key == Qt.Key.Key_Home:
            self.goto_page(1)
            event.accept()
        elif key == Qt.Key.Key_End:
            if self.doc:
                self.goto_page(self.doc.page_count)
            event.accept()
        elif key == Qt.Key.Key_Left:
            if self.direction == "rtl":
                self.next_page()
            else:
                self.prev_page()
            event.accept()
        elif key == Qt.Key.Key_Right:
            if self.direction == "rtl":
                self.prev_page()
            else:
                self.next_page()
            event.accept()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        vw = self.viewport().width()
        vh = self.viewport().height()

        # Canvas background (Requirement 1: pure and distraction-free dark backdrop)
        painter.fillRect(self.viewport().rect(), QColor("#1e2430"))

        if not self.doc or not self.page_tops:
            painter.setPen(QColor("#64748b"))
            painter.setFont(QFont("Vazirmatn", 14))
            painter.drawText(self.viewport().rect(), Qt.AlignmentFlag.AlignCenter, "کتابی بارگذاری نشده است")
            return

        visible_indices = self._get_visible_page_indices()
        for idx in visible_indices:
            pno = idx + 1
            rect = self.get_page_geometry(pno)
            if rect.bottom() < -50 or rect.top() > vh + 50:
                continue

            # 1. Subtle drop shadow
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(10, 15, 26, 120))
            painter.drawRoundedRect(rect.adjusted(2, 3, 3, 4), 4, 4)

            # 2. Pure white book page (Requirement 1: always pure #ffffff)
            painter.setPen(QColor("#cbd5e1"))
            painter.setBrush(QColor("#ffffff"))
            painter.drawRoundedRect(rect, 4, 4)

            # 3. Rendered PDF page content
            pix, words, search_rects = self._get_page_render(pno)
            if pix and not pix.isNull():
                painter.drawPixmap(rect, pix)
            else:
                painter.setPen(QColor("#94a3b8"))
                painter.setFont(QFont("Vazirmatn", 16, QFont.Weight.Bold))
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"{pno}")

            # 4. Non-destructive search highlights
            if search_rects:
                painter.setBrush(QBrush(QColor(250, 204, 21, 130)))
                painter.setPen(QPen(QColor(202, 138, 4), 1))
                for sr in search_rects:
                    painter.drawRoundedRect(sr.translated(rect.topLeft()), 2, 2)

            # 5. User Pins & Annotations for this page
            page_pins = [p for p in self.pins if p.get("page_num") == pno]
            for pin in page_pins:
                ptype = pin.get("type")
                rects = pin.get("rects", [])
                color_hex = pin.get("color", "#fef08a")

                if ptype == "highlight":
                    c = QColor(color_hex)
                    c.setAlpha(130)
                    painter.setBrush(QBrush(c))
                    painter.setPen(Qt.PenStyle.NoPen)
                    for r in rects:
                        painter.drawRoundedRect(QRectF(r).translated(QPointF(rect.topLeft())), 2, 2)
                elif ptype == "underline":
                    pen = QPen(QColor(239, 68, 68), 2)
                    painter.setPen(pen)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    for r in rects:
                        tr = QRectF(r).translated(QPointF(rect.topLeft()))
                        painter.drawLine(int(tr.x()), int(tr.bottom()), int(tr.right()), int(tr.bottom()))
                elif ptype in ("comment", "note", "annotation"):
                    badge_rect = pin.get("badge_rect")
                    if badge_rect:
                        t_badge = QRectF(badge_rect).translated(QPointF(rect.topLeft())).toRect()
                        pin["_drawn_rect"] = t_badge
                        badge_letter = "C" if ptype == "comment" else ("N" if ptype == "note" else "A")
                        painter.setBrush(QBrush(QColor(15, 23, 42, 240)))
                        painter.setPen(QPen(QColor(56, 189, 248), 1))
                        painter.drawRoundedRect(t_badge, 4, 4)
                        painter.setFont(QFont("Vazirmatn", 9, QFont.Weight.Bold))
                        painter.setPen(QColor("#38bdf8"))
                        painter.drawText(t_badge, Qt.AlignmentFlag.AlignCenter, badge_letter)

            # 6. Selected text highlights on this page (Fluent continuous line highlight covering spaces, Requirement 3)
            if self.selecting_page == pno and self.selected_words:
                painter.setBrush(QBrush(QColor(56, 189, 248, 130)))
                painter.setPen(Qt.PenStyle.NoPen)
                for lr in merge_words_into_line_rects(self.selected_words, self.zoom):
                    painter.drawRoundedRect(lr.translated(rect.topLeft()), 2, 2)

            # 7. Crop rect if active
            if self.crop_mode and self.crop_rect and self.selecting_page == pno:
                painter.setPen(QPen(QColor(239, 68, 68), 2, Qt.PenStyle.DashLine))
                painter.setBrush(QBrush(QColor(239, 68, 68, 40)))
                painter.drawRect(self.crop_rect.translated(rect.topLeft()))

        # 8. Reading ruler
        if self.ruler_active:
            painter.setPen(QPen(QColor(56, 189, 248, 200), 2))
            painter.drawLine(0, self.ruler_y, vw, self.ruler_y)

    def _find_nearest_word_index(self, words: List[Tuple], local_pos: QPoint) -> Optional[int]:
        if not words:
            return None
        scale = self.zoom
        mx = local_pos.x() / scale
        my = local_pos.y() / scale

        for i, w in enumerate(words):
            if w[0] <= mx <= w[2] and w[1] <= my <= w[3]:
                return i

        best_idx = None
        min_dist = float("inf")
        for i, w in enumerate(words):
            cx = (w[0] + w[2]) / 2.0
            cy = (w[1] + w[3]) / 2.0
            d = (mx - cx) ** 2 + (my - cy) ** 2
            if d < min_dist:
                min_dist = d
                best_idx = i

        return best_idx if min_dist < 2500 else None

    def mousePressEvent(self, event):
        pos = event.pos()
        clicked_page = None
        local_pos = None
        visible_indices = self._get_visible_page_indices()
        for idx in visible_indices:
            pno = idx + 1
            rect = self.get_page_geometry(pno)
            if rect.contains(pos):
                clicked_page = pno
                local_pos = pos - rect.topLeft()
                break

        if event.button() == Qt.MouseButton.LeftButton:
            # Check if clicked on a pin badge
            for pin in self.pins:
                dr = pin.get("_drawn_rect")
                if dr and dr.contains(pos):
                    self.dragging_pin = pin
                    self.drag_offset = pos - dr.topLeft()
                    self.press_pos = pos
                    self.pin_has_dragged = False
                    event.accept()
                    return

            if clicked_page:
                self.selecting_page = clicked_page
                self.is_dragging = True
                self.press_pos = local_pos
                self.current_pos = local_pos

                if self.crop_mode:
                    self.crop_rect = QRect(self.press_pos, self.current_pos)
                    self.viewport().update()
                    return

                pix, words, _ = self._get_page_render(clicked_page)
                idx = self._find_nearest_word_index(words, local_pos)
                if idx is not None:
                    self.selected_words = [words[idx]]
                    self.selected_text = words[idx][4]
                else:
                    self.selected_words = []
                    self.selected_text = ""
                    self.is_dragging = False
                self.viewport().update()
            else:
                self.clear_selection()

        elif event.button() == Qt.MouseButton.RightButton:
            if clicked_page and not self.selected_text and not self.crop_mode:
                pix, words, _ = self._get_page_render(clicked_page)
                idx = self._find_nearest_word_index(words, local_pos)
                if idx is not None:
                    self.selected_words = [words[idx]]
                    self.selected_text = words[idx][4]
                    self.viewport().update()

            if self.selected_text:
                self.contextMenuRequested.emit(self.selected_text, event.globalPosition().toPoint())
            event.accept()

    def mouseMoveEvent(self, event):
        pos = event.pos()
        if self.dragging_pin and self.drag_offset and self.press_pos:
            diff = pos - self.press_pos
            if diff.manhattanLength() > 4:
                self.pin_has_dragged = True
            new_pos = pos - self.drag_offset
            if "badge_rect" in self.dragging_pin:
                self.dragging_pin["badge_rect"].moveTo(new_pos)
            self.viewport().update()
            return

        if self.ruler_active:
            self.ruler_y = pos.y()
            self.viewport().update()

        # Footnote Hover Preview
        visible_indices = self._get_visible_page_indices()
        for idx in visible_indices:
            pno = idx + 1
            rect = self.get_page_geometry(pno)
            if rect.contains(pos) and not self.is_dragging and not self.crop_mode:
                local_pos = pos - rect.topLeft()
                pix, words, _ = self._get_page_render(pno)
                w_idx = self._find_nearest_word_index(words, local_pos)
                if w_idx is not None:
                    w_str = words[w_idx][4].strip()
                    import re
                    clean_num = re.sub(r'[^\d\*٠-٩۰-۹]', '', w_str)
                    if clean_num:
                        scale = self.zoom
                        foot_words = [w[4] for w in words if w[1] > (rect.height() / scale) * 0.70]
                        fn_found = ""
                        for j, fw in enumerate(foot_words):
                            if clean_num in fw and j < len(foot_words) - 1:
                                fn_found = " ".join(foot_words[j: j + 35])
                                break
                        fn_preview = fn_found or (" ".join(foot_words[:35]) if foot_words else f"ارجاع / پانوشت {w_str}")
                        from PyQt6.QtWidgets import QToolTip
                        QToolTip.showText(event.globalPosition().toPoint(), f"<div style='max-width:380px; font-family: Vazirmatn; line-height: 1.6; font-size:12px;'><b>پانوشت {w_str}:</b><br>{fn_preview}</div>", self)
                break

        if self.is_dragging and self.selecting_page and self.press_pos:
            rect = self.get_page_geometry(self.selecting_page)
            local_pos = pos - rect.topLeft()
            self.current_pos = local_pos

            if self.crop_mode:
                self.crop_rect = QRect(self.press_pos, self.current_pos).normalized()
                self.viewport().update()
                return

            pix, words, _ = self._get_page_render(self.selecting_page)
            if words:
                start_idx = self._find_nearest_word_index(words, self.press_pos)
                end_idx = self._find_nearest_word_index(words, self.current_pos)
                if start_idx is not None and end_idx is not None:
                    i0 = min(start_idx, end_idx)
                    i1 = max(start_idx, end_idx)
                    self.selected_words = words[i0 : i1 + 1]
                    raw_text = " ".join(w[4] for w in self.selected_words)
                    self.selected_text = fix_reversed_arabic_text(raw_text)
                    self.viewport().update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.dragging_pin:
                pin = self.dragging_pin
                self.dragging_pin = None
                self.drag_offset = None
                if not self.pin_has_dragged:
                    self.pinClicked.emit(pin)
                self.pin_has_dragged = False
                self.viewport().update()
                event.accept()
                return

            self.is_dragging = False

            if self.crop_mode and self.crop_rect and self.selecting_page:
                pix, _, _ = self._get_page_render(self.selecting_page)
                if pix:
                    r = self.crop_rect
                    scaled_rect = QRect(r.x() * 2, r.y() * 2, r.width() * 2, r.height() * 2)
                    cropped = pix.copy(scaled_rect)
                    self.crop_mode = False
                    self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
                    self.crop_rect = None
                    self.viewport().update()
                    if not cropped.isNull():
                        self.areaSnapshotCaptured.emit(cropped)

            if self.selected_text:
                self.textSelected.emit(self.selected_text, event.globalPosition().toPoint())

