"""Interactive 2D Knowledge Graph for Naskium Research Desk.
Connects books, highlights, favorites, comments, notes, annotations, fiches, and [[Wikilinks]].
"""
import html
import math
import re
from typing import Any, Dict, List, Optional, Tuple

from PyQt6.QtCore import QPoint, QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QToolTip, QWidget

from ..core import db


class KnowledgeGraphWidget(QWidget):
    """Interactive 2D Knowledge Graph: connects books, fiches, and [[Wikilinks]] (Phase 3)."""
    nodeClicked = pyqtSignal(str, str)  # (node_type, identifier) - double-click: open
    nodeInfo = pyqtSignal(str, str)  # single click: show info box

    def __init__(self, parent=None):
        super().__init__(parent)
        self.nodes = []  # [{"id": str, "label": str, "type": str, "x": float, "y": float, "vx": float, "vy": float, "color": str, "data": dict}]
        self.edges = []  # [(source_idx, target_idx)]
        self.selected_node_idx = None
        self.dragging_node_idx = None
        self.setMouseTracking(True)
        self._dark = True
        self.setStyleSheet("background-color: #0b1329; border: 1px solid #1e3a8a; border-radius: 8px;")

        # Force-Directed Physics Simulation Timer (Obsidian-Style, Task 9)
        self.sim_timer = QTimer(self)
        self.sim_timer.setInterval(30)
        self.sim_timer.timeout.connect(self._step_physics)

    def set_theme(self, theme_name: str):
        self._dark = theme_name in ("black_amoled", "dark", "navy", "persian_blue")
        if self._dark:
            self.setStyleSheet("background-color: #0b1329; border: 1px solid #1e3a8a; border-radius: 8px;")
        elif theme_name == "sepia":
            self.setStyleSheet("background-color: #fcf8f0; border: 1px solid #d5c2a3; border-radius: 8px;")
        else:
            self.setStyleSheet("background-color: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px;")
        self.update()

    def _step_physics(self):
        """Force-directed simulation step: Coulomb repulsion + Hooke spring attraction + damping."""
        if not self.nodes:
            self.sim_timer.stop()
            return

        cx = max(380, self.width() // 2)
        cy = max(320, self.height() // 2)
        n_count = len(self.nodes)

        # 1. Coulomb Repulsion between all pairs
        for i in range(n_count):
            n1 = self.nodes[i]
            for j in range(i + 1, n_count):
                n2 = self.nodes[j]
                dx = n1["x"] - n2["x"]
                dy = n1["y"] - n2["y"]
                d = math.hypot(dx, dy)
                if d < 1.0:
                    dx = 1.0
                    dy = 1.0
                    d = 1.414
                if d < 450.0:
                    f = 1600.0 / (d * d)
                    fx = f * (dx / d)
                    fy = f * (dy / d)
                    n1["vx"] += fx
                    n1["vy"] += fy
                    n2["vx"] -= fx
                    n2["vy"] -= fy

        # 2. Hooke Spring Attraction along edges
        for s_idx, t_idx in self.edges:
            if s_idx < n_count and t_idx < n_count:
                n1 = self.nodes[s_idx]
                n2 = self.nodes[t_idx]
                dx = n2["x"] - n1["x"]
                dy = n2["y"] - n1["y"]
                d = math.hypot(dx, dy)
                rest_len = 90.0
                f = 0.04 * (d - rest_len)
                fx = f * (dx / max(1.0, d))
                fy = f * (dy / max(1.0, d))
                n1["vx"] += fx
                n1["vy"] += fy
                n2["vx"] -= fx
                n2["vy"] -= fy

        # 3. Central Gravity & Position Update with Damping
        total_energy = 0.0
        w_bounds = max(200, self.width() - 40)
        h_bounds = max(200, self.height() - 40)

        for i, n in enumerate(self.nodes):
            if i == self.dragging_node_idx or n.get('pinned'):
                continue

            # Gravity towards center
            dx_c = cx - n["x"]
            dy_c = cy - n["y"]
            n["vx"] += dx_c * 0.004
            n["vy"] += dy_c * 0.004

            # Velocity Damping
            n["vx"] *= 0.85
            n["vy"] *= 0.85

            # Clamp velocity
            n["x"] += max(-16.0, min(16.0, n["vx"]))
            n["y"] += max(-16.0, min(16.0, n["vy"]))

            # Keep inside visible window
            n["x"] = max(30, min(w_bounds, n["x"]))
            n["y"] = max(30, min(h_bounds, n["y"]))

            total_energy += abs(n["vx"]) + abs(n["vy"])

        self.update()
        if total_energy < 0.2 and self.dragging_node_idx is None:
            self.sim_timer.stop()

    def build_graph(self):
        """Construct graph nodes from library books, fiches, highlights, favorites, comments, notes, annotations, and [[Wikilinks]] (Requirement 12)."""
        self.nodes = []
        self.edges = []
        node_map = {}

        # 1. Book Nodes
        con = db.get_library_connection(readonly=True)
        books = con.execute("SELECT id, title, author, fann, path FROM books").fetchall()
        con.close()

        book_cats = {}
        for b in books:
            b_id = f"book_{b['id']}"
            idx = len(self.nodes)
            node_map[b_id] = idx
            b_cat = b["fann"] or "عمومی"
            book_cats.setdefault(b_cat, []).append(idx)
            self.nodes.append({
                "id": b_id,
                "label": f" {(b['title'] or 'Book')[:22]}",
                "type": "book",
                "x": 0.0, "y": 0.0,
                "vx": 0.0, "vy": 0.0,
                "data": dict(b)
            })

        # Inter-book edges based on shared category
        for cat_nodes in book_cats.values():
            if len(cat_nodes) > 1:
                for ci in range(len(cat_nodes) - 1):
                    self.edges.append((cat_nodes[ci], cat_nodes[ci + 1]))

        # 2. All Curated Items (Highlights, Favorites, Comments, Notes, Annotations, Research Fiches)
        items = db.get_curated_items()
        concept_map = {}
        book_items_map = {}

        type_icons = {
            "highlight": "",
            "favorite": "⭐",
            "comment": "",
            "note": "",
            "annotation": "",
            "research_fiche": "",
        }

        for it in items:
            cat = it.get("category") or "highlight"
            item_id = it.get("id")
            node_id = f"{cat}_{item_id}"
            item_idx = len(self.nodes)
            node_map[node_id] = item_idx

            quote = (it.get("quote") or "").strip()
            note = (it.get("user_note") or "").strip()
            icon = type_icons.get(cat, "")
            disp_label = (note or quote)[:18] or cat

            self.nodes.append({
                "id": node_id,
                "label": f"{icon} {disp_label}",
                "type": cat,
                "x": 0.0, "y": 0.0,
                "vx": 0.0, "vy": 0.0,
                "color": it.get("color", "#fef08a"),
                "data": it
            })

            # Edge: Item -> Parent Book
            b_key = f"book_{it.get('book_id')}"
            if b_key in node_map:
                self.edges.append((item_idx, node_map[b_key]))

            # Track items by book and page for co-occurrence connections
            b_id = it.get("book_id")
            pg = str(it.get("page_num") or "1")
            book_items_map.setdefault((b_id, pg), []).append(item_idx)

            # Edge: [[Wikilinks]] from notes and tags
            combined_text = f"{note} {it.get('tags', '')}"
            links = re.findall(r'\[\[(.*?)\]\]', combined_text)
            for c_name in links:
                c_name = c_name.strip()
                if not c_name:
                    continue
                if c_name not in concept_map:
                    c_idx = len(self.nodes)
                    concept_map[c_name] = c_idx
                    self.nodes.append({
                        "id": f"concept_{c_name}",
                        "label": f" [[{c_name}]]",
                        "type": "concept",
                        "x": 0.0, "y": 0.0,
                        "vx": 0.0, "vy": 0.0,
                        "color": "#14b8a6",
                        "data": {"name": c_name}
                    })
                else:
                    c_idx = concept_map[c_name]
                self.edges.append((item_idx, c_idx))

        # Edge: Connect items on the exact same page or discussion
        for group in book_items_map.values():
            if len(group) > 1:
                for gi in range(len(group) - 1):
                    self.edges.append((group[gi], group[gi + 1]))

        # Initial Layout
        n_count = len(self.nodes)
        cx = max(380, self.width() // 2)
        cy = max(320, self.height() // 2)
        radius = max(180, min(cx, cy) * 0.75) if n_count > 1 else 0

        for i, n in enumerate(self.nodes):
            angle = 2 * math.pi * i / max(1, n_count)
            r = radius if n["type"] == "book" else (radius * 0.75 if n["type"] != "concept" else radius * 0.45)
            n["x"] = cx + r * math.cos(angle)
            n["y"] = cy + r * math.sin(angle)

        self.sim_timer.start()
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.nodes:
            self.build_graph()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Draw Visual Legend at top (Requirement 12)
        legend_items = [
            (" کتاب‌ها", QColor("#2563eb")),
            (" هایلایت", QColor("#eab308")),
            ("⭐ برگزیده", QColor("#f43f5e")),
            (" دیدگاه", QColor("#10b981")),
            (" یادداشت", QColor("#8b5cf6")),
            (" حاشیه", QColor("#f97316")),
            (" فیش پژوهش", QColor("#06b6d4")),
            (" مفهوم", QColor("#14b8a6")),
        ]
        painter.setFont(QFont("Vazirmatn", 8))
        lx = 14
        for l_txt, l_col in legend_items:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(l_col)
            painter.drawEllipse(lx, 14, 8, 8)
            painter.setPen(QColor("#cbd5e1" if self._dark else "#1e293b"))
            painter.drawText(lx + 12, 22, l_txt)
            lx += len(l_txt) * 9 + 26

        # Draw Edges
        pen_edge = QPen(QColor(56, 189, 248, 80) if self._dark else QColor(37, 99, 235, 110), 1, Qt.PenStyle.SolidLine)
        painter.setPen(pen_edge)
        for s_idx, t_idx in self.edges:
            if s_idx < len(self.nodes) and t_idx < len(self.nodes):
                n1 = self.nodes[s_idx]
                n2 = self.nodes[t_idx]
                painter.drawLine(int(n1["x"]), int(n1["y"]), int(n2["x"]), int(n2["y"]))

        # Draw Nodes
        font = QFont("Vazirmatn", 9)
        painter.setFont(font)

        type_colors = {
            "book": (16, QColor(37, 99, 235), QColor(96, 165, 250)),
            "highlight": (10, QColor(234, 179, 8), QColor(253, 224, 71)),
            "favorite": (12, QColor(244, 63, 94), QColor(251, 113, 133)),
            "comment": (11, QColor(16, 185, 129), QColor(52, 211, 153)),
            "note": (11, QColor(139, 92, 246), QColor(167, 139, 250)),
            "annotation": (11, QColor(249, 115, 22), QColor(251, 146, 60)),
            "research_fiche": (13, QColor(6, 182, 212), QColor(34, 211, 238)),
            "concept": (13, QColor(20, 184, 166), QColor(45, 212, 191)),
        }

        for i, n in enumerate(self.nodes):
            x, y = int(n["x"]), int(n["y"])
            ntype = n["type"]
            cfg = type_colors.get(ntype, (11, QColor(217, 119, 6), QColor(251, 191, 36)))
            r, brush_col, pen_col = cfg[0], cfg[1], cfg[2]
            brush = QBrush(brush_col)
            pen = QPen(pen_col, 2 if ntype in ("book", "concept") else 1)

            if self.selected_node_idx == i:
                pen = QPen(QColor(239, 68, 68), 3)

            painter.setPen(pen)
            painter.setBrush(brush)
            painter.drawEllipse(QPoint(x, y), r, r)

            # Node Label
            painter.setPen(QColor("#f8fafc" if self._dark else "#0f172a"))
            label = n["label"]
            text_rect = QRect(x - 70, y + r + 2, 140, 20)
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, label)

    def _node_at(self, pt):
        for i, n in enumerate(self.nodes):
            if math.hypot(n["x"] - pt.x(), n["y"] - pt.y()) <= 20:
                return i
        return None

    def mousePressEvent(self, event):
        i = self._node_at(event.pos())
        if event.button() == Qt.MouseButton.RightButton:
            # Right-drag moves the node manually.
            if i is not None:
                self.dragging_node_idx = i
                self.selected_node_idx = i
                self.update()
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            if i is not None:
                self.selected_node_idx = i
                n = self.nodes[i]
                self.nodeInfo.emit(n["type"], n["id"])
                self.update()
            else:
                self.selected_node_idx = None
                self.update()

    def mouseDoubleClickEvent(self, event):
        # Double left-click goes to the book.
        if event.button() != Qt.MouseButton.LeftButton:
            return
        i = self._node_at(event.pos())
        if i is not None:
            n = self.nodes[i]
            self.selected_node_idx = i
            self.nodeClicked.emit(n["type"], n["id"])
            self.update()

    def mouseMoveEvent(self, event):
        if self.dragging_node_idx is not None and self.dragging_node_idx < len(self.nodes):
            self.nodes[self.dragging_node_idx]["x"] = event.pos().x()
            self.nodes[self.dragging_node_idx]["y"] = event.pos().y()
            self.nodes[self.dragging_node_idx]["vx"] = 0.0
            self.nodes[self.dragging_node_idx]["vy"] = 0.0
            if not self.sim_timer.isActive():
                self.sim_timer.start()
            self.update()
        else:
            # Tooltip on hover
            pt = event.pos()
            hovered = False
            for n in self.nodes:
                dist = math.hypot(n["x"] - pt.x(), n["y"] - pt.y())
                if dist <= 20:
                    d = n.get("data", {})
                    if n["type"] == "book":
                        tip = f"<b>کتاب: {d.get('title', '')}</b><br>نویسنده: {d.get('author', '-')}<br>موضوع: {d.get('fann', '-')}"
                    elif n["type"] == "concept":
                        tip = f"<b>مفهوم دانشی: [[{d.get('name', '')}]]</b>"
                    else:
                        tip = f"<b>کتاب: {d.get('book_title', '')} (ص {d.get('page_num', '1')})</b><br>{html.escape((d.get('quote') or d.get('user_note') or '')[:300])}"
                    QToolTip.showText(event.globalPosition().toPoint(), f"<div style='max-width:320px; line-height:1.6; font-size:12px;'>{tip}</div>", self)
                    hovered = True
                    break
            if not hovered:
                QToolTip.hideText()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            if self.dragging_node_idx is not None and self.dragging_node_idx < len(self.nodes):
                n = self.nodes[self.dragging_node_idx]
                n["pinned"] = True
                n["vx"] = n["vy"] = 0.0
            self.dragging_node_idx = None
        if not self.sim_timer.isActive():
            self.sim_timer.start()
