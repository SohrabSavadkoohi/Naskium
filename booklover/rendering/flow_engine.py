"""Flow-Layout Rendering Engine for EPUB, MOBI, AZW3, DOCX, TXT, MD, and BOK.
Converts flow documents to cleanly formatted, responsive HTML/CSS with
full typography controls (font, size, line-height, margins, RTL layout, themes).
Renders using PyQt6 QWebEngineView with 2-page book spread support and smooth continuous scroll.
"""
import html
import json
import os
import pathlib
import re
import unicodedata
import zipfile
from typing import Any, Dict, List, Optional, Tuple
import xml.etree.ElementTree as ET

from PyQt6.QtCore import QPoint, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QDesktopServices, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (QMenu, QMessageBox, QVBoxLayout, QWidget)

from ..i18n import t
from ..normalization import normalize


class FlowDocument:
    """Parses and extracts sections/chapters from reflowable documents."""

    def __init__(self, file_path: str):
        self.file_path = file_path
        self.title = pathlib.Path(file_path).stem
        self.sections: List[Dict[str, Any]] = []
        self.toc: List[Tuple[int, str, int]] = []
        self.images: Dict[str, bytes] = {}
        self._parse()

    def _parse(self):
        suffix = pathlib.Path(self.file_path).suffix.lower()
        if suffix == ".epub":
            self._load_epub()
        elif suffix in (".htm", ".html"):
            self._load_html()
        elif suffix == ".doc":
            self._load_doc()
        elif suffix in (".mobi", ".azw", ".azw3"):
            self._load_mobi()
        elif suffix == ".bok":
            self._load_bok()
        else:
            self._load_txt()

    def _load_txt(self):
        content = ""
        for enc in ("utf-8", "utf-8-sig", "windows-1256", "cp1256", "latin-1"):
            try:
                content = pathlib.Path(self.file_path).read_text(encoding=enc)
                break
            except Exception:
                continue

        lines = [l.strip() for l in content.splitlines()]
        paragraphs = []
        cur_p = []
        for l in lines:
            if not l:
                if cur_p:
                    paragraphs.append(" ".join(cur_p))
                    cur_p = []
            else:
                cur_p.append(l)
        if cur_p:
            paragraphs.append(" ".join(cur_p))

        if not paragraphs:
            paragraphs = [content]

        self.sections = []
        chunk_size = 25
        for i in range(0, len(paragraphs), chunk_size):
            chunk = paragraphs[i : i + chunk_size]
            page_no = (i // chunk_size) + 1
            body = "".join(f"<p style='margin-bottom: 12px; line-height: 1.9;'>{html.escape(p)}</p>" for p in chunk)
            self.sections.append({
                "title": f"صفحه {page_no}",
                "chapter": self.title,
                "content": body,
                "seq": page_no
            })

    def _load_epub(self):
        try:
            with zipfile.ZipFile(self.file_path, "r") as z:
                try:
                    container_xml = z.read("META-INF/container.xml")
                    root = ET.fromstring(container_xml)
                    opf_path = ""
                    for elem in root.iter():
                        if elem.tag.endswith("rootfile"):
                            opf_path = elem.attrib.get("full-path", "")
                            break
                except Exception:
                    opf_path = ""

                if not opf_path:
                    opf_path = "OEBPS/content.opf"

                opf_dir = str(pathlib.PurePosixPath(opf_path).parent)
                if opf_dir == ".":
                    opf_dir = ""

                opf_data = z.read(opf_path)
                opf_root = ET.fromstring(opf_data)

                manifest = {}
                for item in opf_root.iter():
                    if item.tag.endswith("item"):
                        item_id = item.attrib.get("id")
                        href = item.attrib.get("href")
                        media_type = item.attrib.get("media-type", "").lower()
                        if item_id and href:
                            full_href = f"{opf_dir}/{href}" if opf_dir else href
                            if "html" in media_type:
                                manifest[item_id] = full_href
                            elif "image" in media_type or href.lower().endswith((".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp")):
                                try:
                                    img_bytes = z.read(full_href)
                                    self.images[href] = img_bytes
                                    self.images[full_href] = img_bytes
                                    self.images[pathlib.PurePosixPath(href).name] = img_bytes
                                except Exception:
                                    pass

                spine_items = []
                for itemref in opf_root.iter():
                    if itemref.tag.endswith("itemref"):
                        idref = itemref.attrib.get("idref")
                        if idref in manifest:
                            spine_items.append(manifest[idref])

                seq = 1
                for href in spine_items:
                    try:
                        raw_html = z.read(href).decode("utf-8", errors="replace")
                        body_match = re.search(r"<body[^>]*>(.*?)</body>", raw_html, flags=re.DOTALL | re.IGNORECASE)
                        clean_content = body_match.group(1) if body_match else raw_html
                        title_match = re.search(r"<h[1-3][^>]*>(.*?)</h[1-3]>", clean_content, flags=re.IGNORECASE)
                        sec_title = re.sub(r"<[^>]+>", "", title_match.group(1)).strip() if title_match else f"Chapter {len(self.toc) + 1}"
                        if not sec_title:
                            sec_title = f"Chapter {len(self.toc) + 1}"

                        self.sections.append({
                            "title": f"{sec_title} (ص {seq})",
                            "chapter": sec_title,
                            "content": clean_content,
                            "seq": seq
                        })
                        seq += 1
                    except Exception:
                        continue
        except Exception:
            self._load_txt()

    def _load_html(self):
        content = ""
        for enc in ("utf-8", "utf-8-sig", "windows-1256", "cp1256", "latin-1"):
            try:
                content = pathlib.Path(self.file_path).read_text(encoding=enc)
                break
            except Exception:
                continue
        body_match = re.search(r"<body[^>]*>(.*?)</body>", content, flags=re.DOTALL | re.IGNORECASE)
        clean_html = body_match.group(1) if body_match else content
        self.sections = [{"title": self.title, "chapter": self.title, "content": clean_html, "seq": 1}]

    def _load_doc(self):
        self._load_txt()

    def _load_mobi(self):
        self._load_txt()

    def _load_bok(self):
        """BOK (Shamela): may be MDB database, zip, HTML or plain text.
        Never crash: unknown binary shows an honest message section."""
        try:
            head = pathlib.Path(self.file_path).read_bytes()[:64]
        except Exception:
            head = b""
        if head[:2] == b"PK":  # zip container: try epub-like, else text members
            try:
                with zipfile.ZipFile(self.file_path) as z:
                    names = [n for n in z.namelist()
                             if n.lower().endswith((".htm", ".html", ".xhtml", ".txt"))]
                    self.sections = []
                    for i, name in enumerate(names, 1):
                        raw = z.read(name).decode("utf-8", "replace")
                        body = re.search(r"<body[^>]*>(.*?)</body>", raw, re.S | re.I)
                        content = body.group(1) if body else html.escape(raw)
                        self.sections.append({"title": pathlib.PurePosixPath(name).stem,
                                              "chapter": self.title, "content": content, "seq": i})
                    if self.sections:
                        return
            except Exception:
                pass
        if b"Standard Jet DB" in head or head[:4] == b"\x00\x01\x00\x00":
            # MS Access MDB (classic Shamela .bok): read via ODBC if available
            if self._load_bok_mdb():
                return
            self.sections = [{"title": self.title, "chapter": self.title, "seq": 1,
                              "content": "<p>این فایل BOK از نوع پایگاه دادهٔ شامله (MDB) است و درایور خواندن آن روی این سیستم در دسترس نیست. آن را با برنامهٔ شامله باز کنید یا به EPUB/PDF تبدیل کنید.</p>"}]
            return
        self._load_txt()

    def _load_bok_mdb(self) -> bool:
        """Shamela MDB via pure-Python access-parser (old Jet format that
        modern Access ODBC refuses), falling back to pyodbc."""
        def fix(s):
            if not isinstance(s, str):
                return s
            try:
                return s.encode("latin-1").decode("cp1256")
            except Exception:
                return s
        try:
            from access_parser import AccessParser
            db = AccessParser(self.file_path)
            text_table = None
            for name in db.catalog:
                if name.lower().startswith("b") and name[1:].isdigit():
                    text_table = name
                    break
            if not text_table:
                for name in db.catalog:
                    try:
                        cols = db.parse_table(name)
                    except Exception:
                        continue
                    if "nass" in cols and len(cols["nass"]) > 0:
                        text_table = name
                        break
            if not text_table:
                return False
            table = db.parse_table(text_table)
            rows = [fix(r) for r in table.get("nass", []) if r]
            if not rows:
                return False
            toc_name = "t" + text_table[1:]
            if toc_name in db.catalog:
                try:
                    toc = db.parse_table(toc_name)
                    self.toc = [(1, fix(tit), int(i)) for tit, i in
                                zip(toc.get("tit", []), toc.get("id", [])) if tit]
                except Exception:
                    pass
            self.sections = []
            for i, row in enumerate(rows, 1):
                body = "".join(f"<p>{html.escape(p)}</p>"
                               for p in str(row).split("\r") if p.strip())
                self.sections.append({"title": f"صفحه {i}", "chapter": self.title,
                                      "content": body or f"<p>{html.escape(str(row))}</p>",
                                      "seq": i})
            return True
        except Exception:
            pass
        try:
            import pyodbc
        except Exception:
            return False
        conn_str = (r"Driver={Microsoft Access Driver (*.mdb, *.accdb)};DBQ="
                    + self.file_path + ";")
        try:
            conn = pyodbc.connect(conn_str, timeout=5)
            cur = conn.cursor()
            tables = [r.table_name for r in cur.tables(tableType="TABLE")]
            text_table = None
            for name in tables:
                cols = [c.column_name.lower() for c in cur.columns(table=name)]
                if any(c in cols for c in ("nass", "text", "matn")):
                    text_table = (name, cols)
                    break
            if not text_table:
                conn.close()
                return False
            name, cols = text_table
            text_col = next(c for c in cols if c in ("nass", "text", "matn"))
            cur.execute(f"SELECT [{text_col}] FROM [{name}]")
            rows = [str(r[0]) for r in cur.fetchall() if r[0]]
            conn.close()
            if not rows:
                return False
            self.sections = []
            for i, row in enumerate(rows, 1):
                self.sections.append({"title": f"صفحه {i}", "chapter": self.title,
                                      "content": f"<p>{html.escape(row)}</p>", "seq": i})
            return True
        except Exception:
            return False


def wrap_selection_js(kind: str, color: str = "#fde68a", mark_id: str = "") -> str:
    """JS that wraps the saved selection range continuously.

    Walks every text node intersecting the range, splits the boundary
    text nodes, and wraps each text segment in its own span with the
    same style and no padding/margin. Unlike surroundContents /
    extractContents (which fail or move block elements inside an
    inline span, producing broken/fragmented underlines), this works
    across paragraphs and inline elements and renders as one
    continuous highlight/underline. Returns the number of segments
    wrapped (0 when there is no usable range)."""
    if kind == "underline":
        style = ("span.style.textDecoration='underline';"
                 "span.style.textDecorationColor='#ef4444';"
                 "span.style.textDecorationThickness='2px';"
                 "span.style.textUnderlineOffset='3px';")
        cls = "naskium-ul"
    else:
        style = f"span.style.backgroundColor='{color}';"
        cls = "naskium-hl"
    return (
        "(function(){var r=window.__naskiumRange;"
        "if(!r){var s=window.getSelection();if(!s||!s.rangeCount)return 0;r=s.getRangeAt(0);}"
        "if(r.collapsed)return 0;"
        "var root=r.commonAncestorContainer;"
        "if(root.nodeType===3)root=root.parentNode;"
        "var walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);"
        "var nodes=[];var n;"
        "while(n=walker.nextNode()){if(r.intersectsNode(n)&&n.nodeValue.length)nodes.push(n);}"
        "var wrapped=0;"
        "for(var i=0;i<nodes.length;i++){var node=nodes[i];"
        "var start=(node===r.startContainer)?r.startOffset:0;"
        "var end=(node===r.endContainer)?r.endOffset:node.nodeValue.length;"
        "if(end<=start)continue;"
        "var target=node;"
        "if(end<node.nodeValue.length)target.splitText(end);"
        "if(start>0)target=target.splitText(start);"
        "var span=document.createElement('span');span.className='" + cls + "';"
        "span.setAttribute('data-naskium-mark','" + mark_id + "');"
        + style +
        "target.parentNode.insertBefore(span,target);span.appendChild(target);wrapped++;}"
        "window.__naskiumRange=null;"
        "var sel=window.getSelection();if(sel)sel.removeAllRanges();"
        "return wrapped;})();"
    )


def unwrap_mark_js(mark_id: str) -> str:
    """JS that removes every span created for one highlight/underline
    action (identified by data-naskium-mark), restoring the plain text.
    With an empty mark_id it unwraps the most recent marked group still
    present in the document. Returns the number of spans removed."""
    return (
        "(function(){var mark='" + mark_id + "';"
        "if(!mark){var all=document.querySelectorAll('span[data-naskium-mark]');"
        "if(!all.length)return 0;mark=all[all.length-1].getAttribute('data-naskium-mark');}"
        "var spans=document.querySelectorAll('span[data-naskium-mark=\"' + mark + '\"]');"
        "var removed=0;"
        "for(var i=spans.length-1;i>=0;i--){var sp=spans[i];var parent=sp.parentNode;"
        "if(!parent)continue;"
        "while(sp.firstChild)parent.insertBefore(sp.firstChild,sp);"
        "parent.removeChild(sp);parent.normalize();removed++;}"
        "return removed;})();"
    )


class _FlowPage(QWebEnginePage):
    """Intercept in-book hyperlink clicks.

    The whole book is one generated HTML document, so a book-internal
    link (other chapter file, footnote anchor) must scroll inside this
    document instead of letting Chromium navigate to a non-existent
    file (ERR_FILE_NOT_FOUND). External http(s) links open in the
    system browser; the book view itself never navigates away.
    """

    def acceptNavigationRequest(self, url, nav_type, is_main_frame):
        if nav_type != QWebEnginePage.NavigationType.NavigationTypeLinkClicked:
            return True
        scheme = url.scheme().lower()
        if scheme in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)
            return False
        frag = url.fragment()
        if frag:
            safe = frag.replace("\\", "").replace("'", "")
            self.runJavaScript(
                "(function(){var e=document.getElementById('%s')"
                "||document.querySelector('[name=\'%s\']');"
                "if(e){e.scrollIntoView({block:'start'});return 'ok';}"
                "return 'missing';})();" % (safe, safe))
        return False


class _FlowWebView(QWebEngineView):
    """Web view whose right-click opens Naskium's own selection popup
    (the same one PDF uses), never Chromium's default context menu.

    QWebEngineView does not reliably emit customContextMenuRequested
    for real right-clicks; the supported hook is overriding
    contextMenuEvent and reading lastContextMenuRequest()."""
    contextMenuAt = pyqtSignal(QPoint, str)  # (global_pos, selected_text)

    def contextMenuEvent(self, event):
        event.accept()
        text = ""
        try:
            req = self.lastContextMenuRequest()
            if req is not None:
                text = req.selectedText() or ""
        except Exception:
            text = ""
        self.contextMenuAt.emit(event.globalPos(), text)


class FlowReaderWidget(QWidget):
    """Interactive reflowable reader powered by QWebEngineView (Decision 4).

    The WHOLE book is rendered as one HTML document: every section is a
    <section id="sec-N"> anchor in a single continuously scrolling page
    (no section-by-section paging). The current section ("page") is
    tracked from the scroll position: a JS scroll listener maintains
    window.__naskiumCurrentSeq, polled by a QTimer; changes update
    current_section_idx and emit sectionChanged(seq, total, title).

    Page number for callers: real viewport pages, NOT chapters.
    One page = one viewport height of the whole-book scroll:
    page = floor(scrollY / innerHeight) + 1 (last page at bottom),
    total = ceil(scrollHeight / innerHeight). Reported through
    pageChanged and the current_page/total_pages properties.
    sectionChanged still reports the current chapter/section for TOC.
    """

    textSelected = pyqtSignal(str, QPoint)  # (selected_text, screen_pos)
    selectionAction = pyqtSignal(str, str, QPoint)  # (kind, text, screen_pos)
    sectionChanged = pyqtSignal(int, int, str)  # (current_seq, total_sections, title)
    pageChanged = pyqtSignal(int, int)  # (current_page, total_pages) viewport pages

    def __init__(self, parent=None):
        super().__init__(parent)
        self.doc: Optional[FlowDocument] = None
        self.current_section_idx: int = 0
        self.font_family: str = "Vazirmatn"
        self.font_size: int = 15
        self.line_height: float = 1.9
        self.theme: str = "black_amoled"
        self.direction: str = "rtl"
        self.is_two_page: bool = False
        self._highlight_text = None
        self._pending_seq: Optional[int] = None  # scroll target after (re)load
        self._page_loaded = False
        self._page_current: int = 1
        self._page_total: int = 1
        self._pending_page: Optional[int] = None
        self._init_ui()
        # Poll the JS scroll tracker; cheap (one integer) and robust
        # compared to wiring QWebChannel into every rendered document.
        self._scroll_timer = QTimer(self)
        self._scroll_timer.setInterval(300)
        self._scroll_timer.timeout.connect(self._poll_scroll_section)
        self._scroll_timer.start()

    # -- page-number API for reader_tab ---------------------------------
    @property
    def current_page(self) -> int:
        """Current viewport page (1-based), measured from scroll."""
        return self._page_current if self.doc and self.doc.sections else 1

    @property
    def total_pages(self) -> int:
        """Total viewport pages of the whole-book scroll."""
        return self._page_total if self.doc and self.doc.sections else 1

    def goto_page(self, page: int):
        """Scroll to a viewport page (1-based)."""
        if not self.doc or not self.doc.sections:
            return
        p = max(1, int(page or 1))
        if not self._page_loaded:
            self._pending_page = p
            return
        self.webview.page().runJavaScript(
            "(function(){var ih=window.innerHeight||1;"
            "var maxY=Math.max(0,document.documentElement.scrollHeight-ih);"
            f"window.scrollTo(0,Math.min(maxY,({p}-1)*ih));}})();")

    def prev_page(self):
        self.webview.page().runJavaScript(
            "window.scrollBy(0,-(window.innerHeight||1));")

    def next_page(self):
        self.webview.page().runJavaScript(
            "window.scrollBy(0,(window.innerHeight||1));")

    def clear_document(self):
        """Unload the book completely: no text left in the webview."""
        self.doc = None
        self.current_section_idx = 0
        self._page_current = 1
        self._page_total = 1
        self._page_loaded = False
        self._highlight_text = None
        self._pending_seq = None
        tmp = getattr(self, "_tmp_html", None)
        if tmp:
            try:
                os.unlink(tmp)
            except Exception:
                pass
            self._tmp_html = None
        self.webview.setHtml(
            "<!DOCTYPE html><html><body style=\"background:#ffffff;\"></body></html>")

    def toggle_two_page_mode(self) -> bool:
        """Toggle between single column and 2-page book spread mode (Decision 4)."""
        self.is_two_page = not getattr(self, "is_two_page", False)
        self._render_all()
        return self.is_two_page

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.webview = _FlowWebView(self)
        self.webview.setPage(_FlowPage(self.webview))
        self.webview.page().settings().setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        self.webview.page().settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
        # Right-click: _FlowWebView.contextMenuEvent intercepts it and
        # emits contextMenuAt; Chromium's default menu never appears.
        self.webview.contextMenuAt.connect(self._on_context_menu)
        self.webview.loadFinished.connect(self._on_load_finished)
        layout.addWidget(self.webview)

    def load_document(self, file_path: str, initial_seq: int = 1, highlight_text=None):
        self._page_current = 1
        self._page_total = 1
        self.doc = FlowDocument(file_path)
        total = len(self.doc.sections)
        self.current_section_idx = max(0, min((initial_seq or 1) - 1, total - 1)) if total else 0
        self._highlight_text = highlight_text
        self._pending_seq = self.current_section_idx + 1
        self._render_all()

    def goto_section(self, seq: int, highlight_text=None):
        if not self.doc or not self.doc.sections:
            return
        self.current_section_idx = max(0, min((seq or 1) - 1, len(self.doc.sections) - 1))
        if highlight_text:
            self._highlight_text = highlight_text
        self._scroll_to_section(self.current_section_idx + 1)
        self._emit_section_changed()
        if highlight_text and self._page_loaded:
            self._apply_highlight()

    def prev_section(self):
        if self.current_section_idx > 0:
            self.goto_section(self.current_section_idx)  # seq = idx (1-based prev)

    def next_section(self):
        if self.doc and self.current_section_idx < len(self.doc.sections) - 1:
            self.goto_section(self.current_section_idx + 2)

    def set_typography(self, font_family: Optional[str] = None, font_size: Optional[int] = None, line_height: Optional[float] = None, theme: Optional[str] = None, direction: Optional[str] = None):
        changed = False
        for attr, val in (("font_family", font_family), ("font_size", font_size),
                          ("line_height", line_height), ("theme", theme),
                          ("direction", direction)):
            if val and getattr(self, attr) != val:
                setattr(self, attr, val)
                changed = True
        if changed and self.doc and self.doc.sections:
            self._pending_seq = self.current_section_idx + 1
            self._render_all()

    # -- rendering: whole book, one document ----------------------------
    def _render_all(self):
        if not self.doc or not self.doc.sections:
            self._page_loaded = False
            self.webview.setHtml("<h2>کتاب خالی یا نامعتبر است.</h2>")
            return
        is_two = getattr(self, "is_two_page", False)
        dir_attr = "rtl" if self.direction == "rtl" else "ltr"
        align_css = "text-align: justify;" if self.direction == "rtl" else ""
        layout_css = "column-count: 2; column-gap: 40px;" if is_two else "max-width: 900px; margin: 0 auto;"
        # Efficient build for large books (e.g. 409-section BOK): one join.
        # content-visibility lets Chromium skip off-screen section layout.
        parts = [
            "<!DOCTYPE html><html lang=\"", dir_attr, "\" dir=\"", dir_attr,
            "\"><head><meta charset=\"utf-8\"><style>",
            "body{background-color:#ffffff;color:#111827;font-family:'",
            self.font_family, "',Tahoma,sans-serif;font-size:",
            str(self.font_size), "px;line-height:", str(self.line_height),
            ";padding:40px 60px;", align_css, "}",
            "p{margin-bottom:16px;text-indent:1.5em}",
            "h1,h2,h3,h4{color:#1e3a8a;margin-top:24px;margin-bottom:12px}",
            "img{max-width:100%;height:auto;display:block;margin:16px auto;border-radius:6px}",
            ".book-container{", layout_css, "}",
            "section.naskium-sec{}",  # no content-visibility: estimated heights made scrollHeight (and page total) drift while scrolling
            "mark.naskium-hl,span.naskium-hl{background:#fde68a;padding:0;margin:0}",
            "span.naskium-ul{text-decoration:underline;text-decoration-color:#ef4444;"
            "text-decoration-thickness:2px;text-underline-offset:3px;padding:0;margin:0}",
            "</style></head><body><div class=\"book-container\">",
        ]
        for i, sec in enumerate(self.doc.sections, 1):
            parts.append(f'<section class="naskium-sec" id="sec-{i}" data-seq="{i}">')
            parts.append(sec.get("content", "") or "")
            parts.append("</section>")
        parts.append(
            "</div><script>"
            "window.__naskiumCurrentSeq=1;window.__naskiumRange=null;"
            "document.addEventListener('selectionchange',function(){var s=window.getSelection();"
            "if(s&&s.rangeCount&&s.toString().trim()){window.__naskiumRange=s.getRangeAt(0).cloneRange();}});"
            "document.addEventListener('contextmenu',function(){var s=window.getSelection();"
            "if(s&&s.rangeCount&&s.toString().trim()){window.__naskiumRange=s.getRangeAt(0).cloneRange();}});"
            "(function(){var secs=null,ticking=false;"
            "function collect(){secs=Array.prototype.slice.call(document.querySelectorAll('section.naskium-sec'));}"
            "function update(){ticking=false;if(!secs)collect();"
            "var y=window.scrollY+140,cur=1;"
            "for(var i=0;i<secs.length;i++){if(secs[i].offsetTop<=y){cur=i+1;}else{break;}}"
            "window.__naskiumCurrentSeq=cur;"
            "var ih=window.innerHeight||1,sh=document.documentElement.scrollHeight;"
            "var total=Math.max(1,Math.ceil(sh/ih));"
            "var page=Math.min(total,Math.floor(window.scrollY/ih)+1);"
            "if(window.scrollY+ih>=sh-2)page=total;"
            "window.__naskiumPage=page;window.__naskiumTotalPages=total;}"
            "window.addEventListener('scroll',function(){if(!ticking){ticking=true;requestAnimationFrame(update);}},{passive:true});"
            "window.addEventListener('resize',function(){collect();update();});"
            "collect();update();})();"
            "</script></body></html>"
        )
        self._page_loaded = False
        html_doc = "".join(parts)
        if len(html_doc) > 200000:
            import tempfile, pathlib
            fd, tmp = tempfile.mkstemp(suffix=".html", prefix="naskium_book_")
            with open(fd, "w", encoding="utf-8") as f:
                f.write(html_doc)
            self._tmp_html = tmp
            self.webview.load(QUrl.fromLocalFile(tmp))
        else:
            self.webview.setHtml(html_doc, QUrl("file:///"))

    # Back-compat alias (older callers/tests may use the old name).
    _render_current = _render_all

    def _on_load_finished(self, ok: bool):
        self._page_loaded = bool(ok)
        if not ok or not self.doc or not self.doc.sections:
            return
        seq = self._pending_seq or (self.current_section_idx + 1)
        self._pending_seq = None
        self.current_section_idx = max(0, min(seq - 1, len(self.doc.sections) - 1))
        self._scroll_to_section(seq)
        if self._pending_page:
            page, self._pending_page = self._pending_page, None
            self.goto_page(page)
        self._emit_section_changed()
        self._poll_scroll_section()
        if self._highlight_text:
            self._apply_highlight()

    def _scroll_to_section(self, seq: int):
        if not self._page_loaded:
            self._pending_seq = seq
            return
        self.webview.page().runJavaScript(
            f"(function(){{var e=document.getElementById('sec-{int(seq)}');"
            f"if(e){{window.scrollTo(0,e.offsetTop-20);"
            f"window.__naskiumCurrentSeq={int(seq)};}}}})();")

    def _apply_highlight(self):
        text = (self._highlight_text or "").strip()
        if not text:
            return
        needle = json.dumps(text[:200])
        js = (
            "(function(){var needle=" + needle + ";"
            "var root=document.getElementById('sec-" + str(self.current_section_idx + 1) + "')||document.body;"
            "var walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);"
            "var node;while(node=walker.nextNode()){var i=node.nodeValue.indexOf(needle);"
            "if(i>=0){var r=document.createRange();r.setStart(node,i);"
            "r.setEnd(node,i+needle.length);var m=document.createElement('mark');"
            "m.className='naskium-hl';try{r.surroundContents(m);"
            "m.scrollIntoView({block:'center'});}catch(e){}return;}}})();"
        )
        self.webview.page().runJavaScript(js)

    def _poll_scroll_section(self):
        if not self._page_loaded or not self.doc or not self.doc.sections:
            return
        self.webview.page().runJavaScript(
            "[window.__naskiumCurrentSeq||1,window.__naskiumPage||1,"
            "window.__naskiumTotalPages||1]", self._on_scroll_state)

    def _on_scroll_state(self, state):
        if not self.doc or not self.doc.sections:
            return
        try:
            seq, page, total = (int(state[0]), int(state[1]), int(state[2]))
        except (TypeError, ValueError, IndexError):
            return
        seq = max(1, min(seq, len(self.doc.sections)))
        if seq - 1 != self.current_section_idx:
            self.current_section_idx = seq - 1
            self._emit_section_changed()
        total = max(1, total)
        page = max(1, min(page, total))
        if page != self._page_current or total != self._page_total:
            self._page_current = page
            self._page_total = total
            self.pageChanged.emit(page, total)

    def _emit_section_changed(self):
        if self.doc and self.doc.sections:
            sec = self.doc.sections[self.current_section_idx]
            self.sectionChanged.emit(self.current_section_idx + 1,
                                     len(self.doc.sections),
                                     sec.get("title", ""))

    @staticmethod
    def _copy_to_clipboard(text: str):
        from PyQt6.QtWidgets import QApplication
        QApplication.clipboard().setText(text or "")

    def _on_context_menu(self, global_pos: QPoint, selected_text: str):
        """Right-click in epub/bok/html/... opens exactly the same
        selection popup as PDF (ReaderTab._on_text_selected via
        textSelected): same colours, underline, annotate, comment,
        note, undo, read aloud, favorites, fiche, smart copy, AI,
        peeking. No separate flow menu, no Chromium default menu."""
        text = (selected_text or "").strip()
        if text:
            self.textSelected.emit(selected_text, global_pos)
            return
        # Fallback: Chromium reported no selection; ask the page for
        # the range saved on selectionchange before giving up.
        sel_js = ("(window.__naskiumRange?window.__naskiumRange.toString():'')"
                  "||window.getSelection().toString();")
        self.webview.page().runJavaScript(
            sel_js,
            lambda t: self.textSelected.emit(t, global_pos)
            if t and t.strip() else None)

    def contextMenuEvent(self, event):
        event.accept()  # suppress system default context menu entirely (Requirement 2)
