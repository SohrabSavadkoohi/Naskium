"""Decision 3: Integrated Research WebView (DECISIONS.md).

Replaces fragile MCP/gRPC scraping clients with an in-app QWebEngineView:
categorized catalog of approved scholarly sources (5 categories), instant
filter, pinning of up to 6 favorites, unified search box routed to the
selected source, and right-click "send selection to research notes"
(itemInserted signal: snippet, citation).
"""
import re
import urllib.parse

from ..i18n import t

from PyQt6.QtCore import Qt, QUrl, QThread, pyqtSignal, QSettings
from PyQt6.QtGui import QAction
from PyQt6.QtWebEngineCore import QWebEngineSettings
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QMenu, QMessageBox,
                             QPushButton, QSplitter, QVBoxLayout, QWidget)

_CATEGORY_KEYS = {
    'تراث اسلامی، قرآنی، فقهی و حدیثی': "web_cat_islamic",
    'متون کهن سامی، عبری، تلمود و یهودیت': "web_cat_semitic",
    'مطالعات کتاب مقدس، متون بین\u200cخطی و آباء کلیسا': "web_cat_biblical",
    'کلاسیک یونان و روم باستان، باستان\u200cشناسی و زبان\u200cشناسی': "web_cat_classical",
    'آرشیوهای آکادمیک جهانی و کتابخانه\u200cهای بزرگ': "web_cat_academic",
}

# (category, [(persian_name, slug, homepage, search_template_or_None), ...])
CATALOG = [
    ("تراث اسلامی، قرآنی، فقهی و حدیثی", [
        ("کتابخانه دیجیتال اهل‌بیت", "ablibrary", "https://www.ablibrary.net", None),
        ("المکتبة الشاملة", "shamela", "https://shamela.ws", "https://shamela.ws/search?q={q}"),
        ("سرور جامع الحدیث", "aljam3", "https://aljam3.com", None),
        ("مؤسسه الدرر السنیة", "dorar", "https://dorar.net", "https://dorar.net/hadith/search?q={q}"),
        ("کتابخانه مدرسه فقاهت", "eshia", "https://lib.eshia.ir", None),
        ("مرکز تحقیقات قائمیه", "ghbook", "https://www.ghbook.ir", None),
        ("پایگاه جامع الاحادیث نور", "hadithinoor", "https://hadith.inoor.ir", None),
        ("پایگاه قرآنی نور و تفاسیر", "quraninoor", "https://quran.inoor.ir", None),
        ("نورلایب", "noorlib", "https://www.noorlib.ir", None),
        ("مجمع قرآن کریم", "hqsa", "https://qurancomplex.gov.sa", None),
        ("دایره‌المعارف احادیث نبوی", "hadeeth", "https://hadeethenc.com", None),
        ("الباحث الحدیثی", "bahith", "https://bahith.app", None),
        ("المرجه", "almerja", "https://almerja.com", None),
        ("المنصه", "alminasa", "https://alminasa.ai", None),
        ("دانشنامه آزاد قرآنی", "quranpedia", "https://quranpedia.net", None),
        ("مرکز تفسیر الدراسات القرآنیة", "tafsir", "https://tafsir.net", None),
        ("میراث اسلامی تراث", "turath", "https://turath.io", "https://turath.io/search?q={q}"),
        ("پایگاه پژوهشی اصول و فقه", "usul", "https://usul.ai", None),
        ("کتاب آنلاین", "ketabonline", "https://ketabonline.com", None),
        ("کتابخانه جامع اسلامی", "islamiclibrary", "https://islamiclibrary.org", None),
        ("اسلام‌وب", "islamweb", "https://www.islamweb.net", None),
        ("آرشیو کهن اسلامی", "islamicarchives", "https://islamicarchives.org", None),
        ("پروژه متون کهن اسلامی", "openiti", "https://openiti.org", None),
        ("منابع اسلامی اردو", "islamicurdubooks", "https://islamicurdubooks.com", None),
        ("گنجور", "ganjoor", "https://ganjoor.net", "https://ganjoor.net/search?q={q}"),
        ("پایگاه قرآن‌وب", "alquranweb", "https://alquranweb.com", None),
        ("پایگاه مطالعات قرآنی قاف", "qaf", "https://qaf.ai", None),
    ]),
    ("متون کهن سامی، عبری، تلمود و یهودیت", [
        ("سفاریا", "sefaria", "https://www.sefaria.org", "https://www.sefaria.org/search?q={q}"),
        ("متون و تفاسیر عبری تورات", "alhatorah", "https://mg.alhatorah.org", None),
        ("تنخ مسوره‌ای", "tanakh", "https://www.mechon-mamre.org", None),
        ("میشنا دیجیتال", "emishnah", "https://www.sefaria.org/texts/Mishnah", None),
        ("متون عبری و آرامی تلمود", "mechonmamre", "https://www.mechon-mamre.org", None),
        ("کتابخانه دیجیتال عبری", "hebrewbooks", "https://www.hebrewbooks.org", None),
        ("آرامی جلیلی", "galileanaramaic", "https://www.galileanaramaic.com", None),
        ("جامعه انتشارات یهودی", "jewishbible", "https://jewishbible.org", None),
        ("دانشنامه جوئیش", "jewishencyclopedia", "https://www.jewishencyclopedia.com", None),
        ("کتابخانه مجازی تاریخ و فرهنگ یهود", "jewishvirtuallibrary", "https://www.jewishvirtuallibrary.org", None),
        ("پژوهش‌های تورات", "thetorah", "https://www.thetorah.com", None),
        ("ژورنال مطالعات عبری", "jhsonline", "https://jhsonline.org", None),
        ("مؤسسه پژوهش‌های یهودی", "yivo", "https://yivo.org", None),
        ("طومارهای دریای مرده", "deadseascrolls", "https://www.deadseascrolls.org.il", None),
    ]),
    ("مطالعات کتاب مقدس، متون بین‌خطی و آباء کلیسا", [
        ("STEP Bible", "stepbible", "https://www.stepbible.org", None),
        ("BibleHub", "biblehub", "https://biblehub.com", "https://biblehub.com/search.php?q={q}"),
        ("Blue Letter Bible", "blueletterbible", "https://www.blueletterbible.org", None),
        ("YouVersion", "biblecom", "https://www.bible.com", None),
        ("Bible Gateway", "biblegateway", "https://www.biblegateway.com", "https://www.biblegateway.com/quicksearch/?quicksearch={q}"),
        ("کتابخانه کلاسیک آباء کلیسا CCEL", "ccel", "https://ccel.org", "https://ccel.org/search/fulltext/{q}"),
        ("New Advent", "newadvent", "https://www.newadvent.org", None),
        ("کدکس سینائیتیکوس", "codexsinaiticus", "https://codexsinaiticus.org", None),
        ("مرکز نسخ خطی عهد جدید", "csntm", "https://www.csntm.org", None),
        ("نسخ خطی عهد جدید مجازی", "ntvmr", "https://ntvmr.uni-muenster.de", None),
        ("انجمن کتاب مقدس آمریکا", "americanbible", "https://www.americanbible.org", None),
        ("متون بین‌خطی تحت‌اللفظی", "scripture4all", "https://www.scripture4all.org", None),
        ("Parabible", "parabible", "https://parabible.com", None),
        ("تفاسیر کتاب مقدس", "biblecommentaries", "https://biblecommentaries.com", None),
        ("Bible.org", "bibleorg", "https://bible.org", None),
        ("بیبلیکا", "biblica", "https://www.biblica.com", None),
        ("انجمن ادبیات کتاب مقدس SBL", "sblsite", "https://www.sbl-site.org", None),
        ("کتابخانه دیجیتال واتیکان", "digivatlib", "https://digi.vatlib.it", None),
        ("متون کلاسیک آباء کلیسا", "viapatrum", "https://viapatrum.wordpress.com", None),
        ("نقد متن و متون کهن", "bibcrit", "https://bibcrit.wordpress.com", None),
        ("Bible Odyssey", "bibleodyssey", "https://www.bibleodyssey.org", None),
        ("پروژه الهیاتی آنسلم", "anselmproject", "https://www.anselm-project.com", None),
    ]),
    ("کلاسیک یونان و روم باستان، باستان‌شناسی و زبان‌شناسی", [
        ("پرسئوس", "perseus", "https://www.perseus.tufts.edu", None),
        ("Logeion", "logeion", "https://logeion.uchicago.edu", "https://logeion.uchicago.edu/{q}"),
        ("Livius", "livius", "https://www.livius.org", None),
        ("کتیبه‌های کهن آتیک", "atticinscriptions", "https://www.atticinscriptions.com", None),
        ("کتابخانه یونانی باستان", "thegreeklibrary", "https://www.thegreeklibrary.com", None),
        ("دانشنامه تاریخ جهان", "worldhistory", "https://www.worldhistory.org", "https://www.worldhistory.org/search/?q={q}"),
        ("انجمن باستان‌شناسی کتاب مقدس", "biblicalarchaeology", "https://www.biblicalarchaeology.org", None),
        ("اطلس اماکن کهن", "bibleplaces", "https://www.bibleplaces.com", None),
        ("نقشه‌های تاریخی خاورمیانه", "ibiblemaps", "https://ibiblemaps.com", None),
        ("منابع تاریخ کهن فوردهام", "fordham", "https://sourcebooks.fordham.edu", None),
        ("منابع تاریخی پنسیلوانیا", "upenn", "https://www.upenn.edu", None),
        ("موزه کتاب مقدس", "museumofthebible", "https://www.museumofthebible.org", None),
        ("طومارهای افلاطون", "plato-scroll", "https://plato-scroll.com", None),
    ]),
    ("آرشیوهای آکادمیک جهانی و کتابخانه‌های بزرگ", [
        ("آرشیو اینترنت", "archiveorg", "https://archive.org", "https://archive.org/search?query={q}"),
        ("Open Library", "openlibrary", "https://openlibrary.org", "https://openlibrary.org/search?q={q}"),
        ("آرشیو آنا", "annas-archive", "https://annas-archive.org", "https://annas-archive.org/search?q={q}"),
        ("لایب‌جن", "libgen", "https://libgen.rs", "https://libgen.rs/search.php?req={q}"),
        ("گوگل بوکز", "googlebooks", "https://books.google.com", "https://www.google.com/search?tbm=bks&q={q}"),
        ("گوگل اسکالر", "googlescholar", "https://scholar.google.com", "https://scholar.google.com/scholar?q={q}"),
        ("کتابخانه کنگره آمریکا", "loc", "https://www.loc.gov", "https://www.loc.gov/search/?q={q}"),
        ("هاتی‌تراست", "hathitrust", "https://www.hathitrust.org", None),
        ("OpenAlex", "openalex", "https://openalex.org", "https://openalex.org/works?search={q}"),
        ("Semantic Scholar", "semanticscholar", "https://www.semanticscholar.org", "https://www.semanticscholar.org/search?q={q}"),
        ("CrossRef", "crossref", "https://search.crossref.org", "https://search.crossref.org/search/works?q={q}"),
        ("DOAJ", "doaj", "https://doaj.org", "https://doaj.org/search/articles?ref=quick-search&source=%7B%22query%22%3A%7B%22query_string%22%3A%7B%22query%22%3A%22{q}%22%7D%7D%7D"),
        ("DOAB", "doab", "https://www.doabooks.org", None),
        ("OAPEN", "oapen", "https://www.oapen.org", None),
        ("Zenodo", "zenodo", "https://zenodo.org", "https://zenodo.org/search?q={q}"),
        ("OpenAIRE", "openaire", "https://explore.openaire.eu", None),
        ("کتابخانه دیجیتال الهیات", "thedtl", "https://www.thedtl.org", None),
        ("پرتال علوم انسانی", "ensani", "https://ensani.ir", None),
        ("وان‌لایب", "1lib", "https://1lib.sk", None),
        ("وی‌لایب", "welib", "https://welib.org", None),
        ("کتابخانه پروژه بزرگ کتب", "greatlibraryproject", "https://greatlibraryproject.com", None),
    ]),
]


def highlight_search_terms(raw_text: str, query: str) -> str:
    if not query.strip():
        return raw_text
    pattern = re.compile("(" + re.escape(query.strip()) + ")", re.IGNORECASE)
    return pattern.sub(r"<mark>\1</mark>", raw_text)


def make_arabic_pattern(term: str) -> str:
    return re.escape(term.strip())


class OnlineResultCard(QFrame):
    """Kept for API compatibility with curated_tab imports."""


class OnlineSearchWorker(QThread):
    """Kept for API compatibility; WebView performs searches in-page."""


class OnlineLibrariesWidget(QWidget):
    """Integrated Research WebView (Decision 3)."""

    itemInserted = pyqtSignal(str, str)  # snippet, citation

    def __init__(self, parent=None):
        super().__init__(parent)
        self.settings = QSettings("Naskium", "ResearchWebView")
        self.pinned = [s for s in self.settings.value("pinned", [], type=list) if s][:6]
        self.current = None  # (name, slug, homepage, search_template)
        self._init_ui()
        self._refresh_list("")

    def _init_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        splitter = QSplitter(Qt.Orientation.Horizontal, self)

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        self.lbl_sources = QLabel(t("web_sources"))
        lv.addWidget(self.lbl_sources)
        self.filter_box = QLineEdit()
        self.filter_box.setPlaceholderText(t("web_filter_sources"))
        self.filter_box.textChanged.connect(self._refresh_list)
        lv.addWidget(self.filter_box)
        self.source_list = QListWidget()
        self.source_list.itemClicked.connect(self._on_source_clicked)
        self.source_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.source_list.customContextMenuRequested.connect(self._source_context_menu)
        lv.addWidget(self.source_list)
        splitter.addWidget(left)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        self.btn_back = QPushButton("‹")
        self.btn_back.setToolTip(t("web_tip_back"))
        self.btn_fwd = QPushButton("›")
        self.btn_fwd.setToolTip(t("web_tip_forward"))
        self.btn_reload = QPushButton("⟳")
        self.btn_reload.setToolTip(t("web_tip_reload"))
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText(t("web_search_placeholder"))
        self.search_box.returnPressed.connect(self._do_search)
        self.btn_search = QPushButton(t("web_search"))
        self.btn_search.clicked.connect(self._do_search)
        self.btn_fiche = QPushButton(t("web_send_to_notes"))
        self.btn_fiche.clicked.connect(self._send_selection_to_fiche)
        for w in (self.btn_back, self.btn_fwd, self.btn_reload):
            w.setFixedWidth(34)
            bar.addWidget(w)
        bar.addWidget(self.search_box, 1)
        bar.addWidget(self.btn_search)
        bar.addWidget(self.btn_fiche)
        rv.addLayout(bar)
        self.pinned_row = QHBoxLayout()
        rv.addLayout(self.pinned_row)
        self.webview = QWebEngineView()
        self.webview.page().settings().setAttribute(
            QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        self.webview.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.webview.customContextMenuRequested.connect(self._web_context_menu)
        rv.addWidget(self.webview, 1)
        splitter.addWidget(right)
        splitter.setSizes([300, 900])
        root.addWidget(splitter)

        self.btn_back.clicked.connect(self.webview.back)
        self.btn_fwd.clicked.connect(self.webview.forward)
        self.btn_reload.clicked.connect(self.webview.reload)
        self._refresh_pinned()

    def retranslate_ui(self):
        self.lbl_sources.setText(t("web_sources"))
        self.filter_box.setPlaceholderText(t("web_filter_sources"))
        self.search_box.setPlaceholderText(t("web_search_placeholder"))
        self.btn_search.setText(t("web_search"))
        self.btn_fiche.setText(t("web_send_to_notes"))
        self.btn_back.setToolTip(t("web_tip_back"))
        self.btn_fwd.setToolTip(t("web_tip_forward"))
        self.btn_reload.setToolTip(t("web_tip_reload"))
        self._refresh_list(self.filter_box.text())

    # ---------- catalog / filter / pin ----------
    def _all_sources(self):
        for category, sources in CATALOG:
            for src in sources:
                yield category, src

    def _refresh_list(self, text):
        text = (text or "").strip().lower()
        self.source_list.clear()
        for category, sources in CATALOG:
            visible = [s for s in sources
                       if not text or text in s[0].lower() or text in s[1].lower()]
            if not visible:
                continue
            head = QListWidgetItem(t(_CATEGORY_KEYS.get(category, ""), category))
            head.setFlags(Qt.ItemFlag.NoItemFlags)
            self.source_list.addItem(head)
            for src in visible:
                label = (" " if src[1] in self.pinned else "") + f"{src[0]}  ({src[1]})"
                item = QListWidgetItem(label)
                item.setData(Qt.ItemDataRole.UserRole, src)
                self.source_list.addItem(item)

    def _refresh_pinned(self):
        while self.pinned_row.count():
            child = self.pinned_row.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        by_slug = {s[1]: s for _, s in self._all_sources()}
        for slug in self.pinned:
            src = by_slug.get(slug)
            if not src:
                continue
            btn = QPushButton(" " + src[0])
            btn.clicked.connect(lambda _=False, s=src: self._open_source(s))
            self.pinned_row.addWidget(btn)
        self.pinned_row.addStretch(1)

    def _toggle_pin(self, src):
        slug = src[1]
        if slug in self.pinned:
            self.pinned.remove(slug)
        elif len(self.pinned) >= 6:
            QMessageBox.information(self, "Naskium", t("web_pin_limit"))
            return
        else:
            self.pinned.append(slug)
        self.settings.setValue("pinned", self.pinned)
        self._refresh_list(self.filter_box.text())
        self._refresh_pinned()

    def _source_context_menu(self, pos):
        item = self.source_list.itemAt(pos)
        if not item or not item.data(Qt.ItemDataRole.UserRole):
            return
        src = item.data(Qt.ItemDataRole.UserRole)
        menu = QMenu(self)
        act = QAction(t("web_unpin") if src[1] in self.pinned else t("web_pin"), self)
        act.triggered.connect(lambda: self._toggle_pin(src))
        menu.addAction(act)
        menu.exec(self.source_list.mapToGlobal(pos))

    # ---------- browsing / search / note ----------
    def _on_source_clicked(self, item):
        src = item.data(Qt.ItemDataRole.UserRole)
        if src:
            self._open_source(src)

    def _open_source(self, src):
        self.current = src
        self.webview.setUrl(QUrl(src[2]))

    def _do_search(self):
        query = self.search_box.text().strip()
        if not query:
            return
        if self.current and self.current[3]:
            url = self.current[3].format(q=urllib.parse.quote_plus(query))
        elif self.current:
            host = urllib.parse.urlparse(self.current[2]).netloc
            url = "https://duckduckgo.com/?q=" + urllib.parse.quote_plus(f"site:{host} {query}")
        else:
            url = "https://duckduckgo.com/?q=" + urllib.parse.quote_plus(query)
        self.webview.setUrl(QUrl(url))

    def _send_selection_to_fiche(self):
        def _cb(text):
            text = (text or "").strip()
            if not text:
                QMessageBox.information(self, "Naskium", t("web_no_selection"))
                return
            citation = f"{self.webview.title()} — {self.webview.url().toString()}"
            self.itemInserted.emit(text, citation)
        self.webview.page().runJavaScript("window.getSelection().toString()", _cb)

    def _web_context_menu(self, pos):
        menu = QMenu(self)
        act_fiche = QAction(t("web_send_to_notes"), self)
        act_fiche.triggered.connect(self._send_selection_to_fiche)
        menu.addAction(act_fiche)
        act_copy = QAction(t("web_copy"), self)
        act_copy.triggered.connect(lambda: self.webview.page().triggerAction(
            self.webview.page().WebAction.Copy))
        menu.addAction(act_copy)
        menu.exec(self.webview.mapToGlobal(pos))


class OnlineLibrariesTab(OnlineLibrariesWidget):
    pass


class OnlineLibrariesDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("web_dialog_title"))
        self.resize(1200, 800)
        lay = QVBoxLayout(self)
        self.widget = OnlineLibrariesWidget(self)
        self.itemInserted = self.widget.itemInserted
        lay.addWidget(self.widget)
