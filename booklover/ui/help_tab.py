"""User guide tab for Naskium. Monolingual per active language (fa/en/ar),
content kept in sync with the actual application. No version number is
shown anywhere in the UI."""
import os
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QPushButton, QTextBrowser,
                             QVBoxLayout, QWidget)

from ..core.common_paths import get_books_dir
from ..i18n import get_lang, t


class HelpTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)
        top_bar = QHBoxLayout()
        self.lbl_title = QLabel(t("tab_help"))
        self.lbl_title.setStyleSheet("font-size: 15px; font-weight: bold; color: #3b82f6;")
        self.lbl_title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        top_bar.addWidget(self.lbl_title)
        top_bar.addStretch(1)
        self.btn_open_folder = QPushButton(t("lib_btn_open_folder"))
        self.btn_open_folder.setObjectName("primary")
        self.btn_open_folder.clicked.connect(self._open_books_folder)
        top_bar.addWidget(self.btn_open_folder)
        layout.addLayout(top_bar)
        self.browser = QTextBrowser(self)
        self.browser.setOpenExternalLinks(True)
        self.browser.setStyleSheet(
            "QTextBrowser { border: 1px solid #334155; border-radius: 8px; padding: 14px; font-size: 13px; line-height: 1.9; }"
        )
        layout.addWidget(self.browser)
        self.retranslate_ui()

    def _open_books_folder(self):
        b_dir = get_books_dir()
        if b_dir.exists():
            from ..core.common_paths import open_path
            open_path(b_dir)

    def retranslate_ui(self):
        lang = get_lang()
        if lang == "en":
            self.lbl_title.setText("Naskium Comprehensive User Guide — Designer: Sohrab Savadkoohi")
            self.btn_open_folder.setText("Open Books Folder")
        elif lang == "ar":
            self.lbl_title.setText("دليل الاستخدام الشامل لتطبيق نسكيوم — المصمم: Sohrab Savadkoohi")
            self.btn_open_folder.setText("فتح مجلد الكتب")
        else:
            self.lbl_title.setText("راهنمای جامع استفاده از نرم‌افزار نسکیوم — طراح: Sohrab Savadkoohi")
            self.btn_open_folder.setText("باز کردن پوشهٔ کتاب‌ها")
        self.render_guide()

    def render_guide(self, theme_name: str = None):
        lang = get_lang()
        from .. import settings
        cur_thm = theme_name or settings.load().get("theme", "black_amoled")
        is_dark = cur_thm in ("black_amoled", "persian_blue")
        text_color = "#f8fafc" if is_dark else ("#3e2723" if cur_thm == "sepia" else "#0f172a")
        bg_code = "#000000" if cur_thm == "black_amoled" else ("#1e293b" if is_dark else ("#f4ebd9" if cur_thm == "sepia" else "#e2e8f0"))
        css = f"""<style>
            body, div, p, li, span {{ color: {text_color}; }}
            h1 {{ color: #60a5fa; border-bottom: 2px solid #3b82f6; padding-bottom: 6px; }}
            h2 {{ color: #38bdf8; margin-top: 14px; }}
            b {{ color: {'#93c5fd' if is_dark else '#1d4ed8'}; }}
            code {{ color: #34d399; background: {bg_code}; padding: 2px 6px; border-radius: 4px; }}
            li {{ margin-bottom: 4px; }}
        </style>"""
        if lang == "en":
            self.browser.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
            body = """
<div style="font-family:'Vazirmatn',sans-serif; line-height:1.9; direction:ltr;">
<h1>Naskium — User Guide</h1>
<p><b>Naskium</b> is a local-first library and research reader; your books, notes, and settings stay on your own computer. It has seven tabs: <b>Library, Reader, Research Studio, Search, All Results, Help &amp; Guide, Settings</b>. The side navigation bar switches between tabs and can be collapsed.</p>

<h2>1. Library</h2>
<ul>
<li>Put book files in the <code>resources/books</code> folder (the <b>Open Folder</b> button opens it) and press <b>Refresh</b> to scan it; records of deleted files are removed and new books are text-indexed in the background. On the first run, a guide dialog explains this and shows the books folder path.</li>
<li>The book table shows row, title, author, category, language, format, size, and status. One click selects a book and shows its details below; a double click opens it in the Reader. Several books can be selected at once.</li>
<li>Filters: <b>subject category, file format, language, and smart collections</b> (all collections, books with notes and research notes, recently added). The <b>search box</b> in the same row filters by book title and author as you type — in both the table and the 3D carousel; Arabic/Persian letter variants and diacritics are ignored. Clearing the box restores the full list.</li>
<li>The preview panel shows the cover or first page (clicking the cover opens the book), every metadata field (title, author, category, volume, language, format, size, publisher, year, ISBN, metadata source, status), and a separate scrollable <b>Description &amp; Abstract</b> panel with the full text.</li>
<li><b>Edit</b> changes the selected book's title, author, category, volume, language, publisher, publication year, ISBN, and description.</li>
<li><b>Fetch Metadata</b>: first choose the book's language, then sources are asked one by one in a fixed order and each result is shown for your confirmation — “Confirm &amp; Save” stores it, “Reject &amp; Try Next Source” moves to the next result or source. Source order — Persian: Google Books, NLAI (National Library of Iran), Ketab.ir, NoorLib. Arabic: Google Books, NoorLib, KetabOnline, Shamela, ARUC, Noor-Book, Neelwafurat. Other languages: Google Books, Amazon, OpenLibrary, WorldCat. The same lookup is available inside the Edit dialog as “Fetch Web Metadata”.</li>
<li><b>OCR</b>: batch OCR over every page of the selected book into the index, with progress and cancel.</li>
<li><b>Zotero / RIS</b>: export the whole library to BibTeX or RIS, and import BibTeX/RIS records.</li>
<li><b>Delete Book</b>: removes the selected book's record from the library.</li>
<li><b>3D carousel (main view)</b>: the library opens in the 3D carousel; rotate it with the mouse wheel or by dragging. Books with a cover show the real cover on the card; books without one show a title card. One click selects the front card and shows its details below; a double click opens the book in the Reader. The view button switches between the carousel and the table: in the carousel it reads <b>Table View</b>, in the table it reads <b>3D View</b>. <b>Edit</b> and <b>Fetch Metadata</b> work in the 3D view exactly as in the table, on the selected card. Cover priority: the metadata cover first (stored cover, otherwise fetched), then the book's embedded cover or first page, then the title card; covers are cached so the carousel stays fast, and the cover found by metadata fetch is shown in the confirmation box and saved onto the card.</li>
<li><b>Tools</b> button opens the tools dialog: <b>batch metadata</b> (you choose the language first; only books of that language are processed and only empty fields are filled — existing metadata is never overwritten; a backup copy of the database is taken before every run and every filled field is logged, and <b>Undo last batch run</b> restores exactly those fields), <b>duplicates report</b> (same file hash, same ISBN, or same normalized title and author; report only, nothing is deleted and every publisher's edition stays, with publisher and year shown), <b>backup / restore</b> (one zip with the databases, progress, covers and settings; restore asks for confirmation and needs a restart), <b>reading stats</b> (unfinished books with current and total pages, recorded reading time, and speed in pages per hour; time and pages are recorded while a book is open in the Reader, so older reading shows no data yet), <b>notes export</b> to PDF or Word, <b>index status</b> (books, indexed books, percentage, index rows), and the <b>local API</b> on <code>127.0.0.1:8765</code> (this computer only, never the internet) with routes <code>/search?q=</code>, <code>/books</code>, <code>/book?id=</code>, <code>/notes</code>, <code>/stats</code>, <code>/duplicates</code>, <code>/index</code>, <code>/semantic?q=</code>, <code>/categories</code>, <code>/authors</code>, <code>/recent</code>, <code>/health</code>; plugins placed in the <code>resources/plugins</code> folder can add routes.</li>
</ul>

<h2>2. Reader</h2>
<ul>
<li>Open books are browser-style tabs: <b>+</b> opens another book in a new tab and the × at the top-right of a tab closes that book; closing the last tab unloads the book completely, and closing a background tab leaves the book you are reading untouched.</li>
<li><b>Open Book</b> opens a file from any path. Formats: PDF in the fixed-page viewer with continuous page scrolling; EPUB, BOK (Shamela), MOBI, AZW3, DOCX, TXT, MD, and HTML in the flow reader, where the whole book is one continuous scroll.</li>
<li>In flow books one <b>page</b> is one screen height of that scroll; the page number and total follow your scroll position, not the chapters. The table of contents still jumps by chapter and section.</li>
<li>Top toolbar: <b>dual reading</b> (a second book beside or above the first, with a close-second-book button), <b>split view</b> (two pages of one book), <b>Save Book</b>, <b>Print</b>, <b>Right to Left / Left to Right</b> direction buttons, <b>Listen</b>, page <b>OCR</b>, and <b>Ask AI</b>.</li>
<li><b>Listen</b> reads the selection or page aloud with neural voices and automatic language detection (Persian, Arabic, Hebrew, English); press again to stop.</li>
<li>The floating bottom bar: zoom in/out, fit to <b>Width</b> or <b>Height</b>, a page-number box (type a number and press Enter), previous/next page, and <b>Focus</b> mode.</li>
<li>The side tool bar: <b>Pages</b> (page thumbnails), <b>Outline</b> (the book's table of contents), <b>Bookmarks</b>, this book's additions panel (highlights, underlines, annotations, comments, notes), and <b>page snapshot</b> (draw an area or capture the whole page; the image is copied to the clipboard).</li>
<li>Select text and right-click: the same selection popup appears in <b>every format</b> — six highlight colours, <b>Underline</b>, <b>Annotate</b>, <b>Add Comment</b>, <b>Add Note</b>, <b>Undo</b> (removes the last added item from the database and from the page), <b>Read aloud</b>, <b>Add to Favorites</b>, <b>Add to Research Note</b>, <b>Smart Copy</b> with full citation, <b>Ask AI</b>, and <b>Portal Peeking</b> (preview a referenced page without losing your place).</li>
<li>Annotation, comment, and note badges appear on the page; clicking a badge opens its text and dragging moves it. Hovering a footnote number previews the footnote.</li>
<li>The AI panel answers questions about <b>This Book</b>, <b>Multiple Books</b>, or <b>All Books</b>. Relevant pages are first retrieved from the library index (for an unindexed open book, from the book itself, including the page on screen) and the answer is written only from those pages: every claim carries a numbered citation such as [S1], and clicking a citation — or its entry in the source list under the answer — jumps to that book and page. If no relevant passage is found, the question is not sent to the AI at all. Research Pack is generated only when you ask: mark any answer with <b>Add this answer to Research Pack</b> under it, then press the <b>Research Pack</b> button — only the marked answers, with their page-cited sources and excerpts, are exported as a .zip holding Markdown, HTML and JSON files. Unmarked answers are never included; clearing the chat clears the session.</li>
<li>The book page itself always stays white with dark text, in every theme.</li>
<li>The vertical tool menu follows the <b>book's language</b>: right side for Persian/Arabic books, left side for English books, in every format. Hyperlinks inside books never break the reader: web links open in your system browser and internal links jump inside the book. The area snapshot lets you drag a rectangle over exactly the region you want; only that region is captured.</li>
</ul>

<h2>3. Research Studio</h2>
<p>The Research Studio has five views, switched by the buttons at its top:</p>
<ul>
<li><b>Notes Favorites</b>: three sub-tabs — <b>Highlights</b>, <b>Favorites</b>, and <b>Research Notes</b>. On each card: <b>Jump to Reader</b> (opens that book and page), <b>Copy with Details</b>, <b>Academic Citation (20 Styles)</b>, and <b>Delete</b>. <b>Add Manual Fiche</b> and <b>Refresh</b> are also here.</li>
<li><b>Knowledge Graph</b>: a 2D graph of books, notes/highlights and [[concepts]] written in notes, with edges between same-category books, each note and its book, notes on the same page, and concept links. Right-drag a node to move it — it stays pinned where you drop it; one left click shows its information box; a double left click goes to that book.</li>
<li><b>Obsidian</b> button: two-way sync with an Obsidian vault. Choose the vault folder once (it is remembered); every book is written to <code>Books/</code>, every note to <code>Notes/</code> with a [[book]] link, plus an index file. Editing the note text inside Obsidian and syncing again brings the edit back into Naskium; re-sync updates in place without duplicates and touches nothing outside the chosen vault.</li>
<li><b>Writing</b>: a research writing editor with an evidence panel (highlights, favorites, comments, notes, annotations, research notes), insert selected note as footnote, reload evidence, <b>Claim Comparison</b> with insert-result-into-text, and <b>Export Word (.docx)</b>.</li>
<li><b>Online Libraries</b>: a research web view with 97 approved scholarly sources in 5 categories; pin up to 6 favorites, search the selected source from one box, move with back/forward/reload, and send selected text to your notes and writing with <b>Send to Notes</b>.</li>
<li><b>Smart Translator</b> (Kaman-style academic translation): open a file, choose direction (English to Persian, Arabic to Persian, Persian to English), previous/next page, translate this page or all pages, stop, export the translation, and check for engine updates. Source and target text are shown side by side.</li>
</ul>

<h2>4. Search</h2>
<ul>
<li>Full-text search over indexed books, including Persian and Arabic books (EPUB, BOK, PDF, TXT, DOCX, HTML). Letter variants (ي/ی, ك/ک, ة/ه), diacritics, tatweel, and half-spaces are normalized, so either spelling finds the text.</li>
<li><b>Search Scope</b>: All Books, Subject Category (choose a category), Multiple Books (pick several from a list, with Select All / Clear All), or a Single Book.</li>
<li><b>Search Mode</b>: Exact Phrase, All words on page, or Any word. <b>Layer</b>: Body + Footnotes, Body only, or Footnotes only.</li>
<li>The <b>Exact (no prefixes)</b> and <b>Ignore Diacritics</b> options refine Arabic and Persian searching.</li>
<li>Results first appear as the <b>Top 10 Results</b>; <b>Read</b> opens a hit in the Reader with the matched text highlighted, and the view-all button sends everything to the All Results tab.</li>
</ul>

<h2>5. All Results</h2>
<ul>
<li>Every hit of the last search in one table: book, page, layer, and text snippet.</li>
<li><b>Read</b> opens a row in the Reader and <b>Add to Favorites</b> saves the selected result to Favorites.</li>
</ul>

<h2>6. Help &amp; Guide</h2>
<ul>
<li>This tab; the <b>Open Books Folder</b> button at its top opens the books folder in the file explorer.</li>
</ul>

<h2>7. Settings</h2>
<ul>
<li><b>Interface Language</b>: Persian, Arabic, or English; the whole interface follows the chosen language only.</li>
<li><b>Theme</b>: Black AMOLED, Light, Persian Blue, and Warm Sepia.</li>
<li><b>AI Providers &amp; Auto-Failover</b>: choose the active/primary provider (Google Gemini, Groq, DeepSeek, Anthropic Claude, OpenAI ChatGPT, Alibaba Qwen, Moonshot Kimi, Ollama (Local), LM Studio (Local)) and enable automatic model rotation on rate limits or outages.</li>
<li>For each provider: enabled in the failover queue, model name, API key, and server endpoint, with <b>Save</b> and <b>Test Connection</b>. Keys are stored encrypted on this computer (Windows DPAPI); local models need no key.</li>
</ul>
</div>
            """
        elif lang == "ar":
            self.browser.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            body = """
<div style="font-family:'Vazirmatn',sans-serif; line-height:1.9; direction:rtl;">
<h1>دليل استخدام نسكيوم</h1>
<p><b>نسكيوم</b> مكتبة وقارئ بحثي يعمل محلياً؛ كتبك وجذاذاتك وإعداداتك تبقى على حاسوبك. فيه سبعة تبويبات: <b>المكتبة، القارئ، استوديو البحث، البحث، جميع النتائج، دليل الاستخدام، الإعدادات</b>. شريط التنقل الجانبي يبدّل بين التبويبات ويمكن طيّه.</p>

<h2>١. المكتبة</h2>
<ul>
<li>ضع ملفات الكتب في مجلد <code>resources/books</code> (زر <b>فتح المجلد</b> يفتحه) واضغط <b>تحديث</b> لفحصه؛ تُحذف سجلات الملفات المحذوفة وتُفهرس الكتب الجديدة نصياً في الخلفية. عند أول تشغيل يظهر مربع حوار إرشادي يشرح ذلك ويعرض مسار مجلد الكتب.</li>
<li>جدول الكتب يعرض الرديف والعنوان والمؤلف والتصنيف واللغة والصيغة والحجم والحالة. نقرة واحدة تختار الكتاب وتعرض بياناته أسفل الجدول، ونقرتان تفتحانه في القارئ. يمكن اختيار عدة كتب معاً.</li>
<li>المرشحات: <b>التصنيف الموضوعي، صيغة الملف، اللغة، والمجموعات الذكية</b> (جميع المجموعات، كتب بملاحظات وجذاذات، المضافة حديثاً). و<b>صندوق البحث</b> في الصف نفسه يصفّي بعنوان الكتاب والمؤلف أثناء الكتابة، في الجدول والعرض ثلاثي الأبعاد معاً؛ وتُتجاهل فروق الحروف العربية والفارسية والتشكيل. مسح الصندوق يعيد القائمة كاملة.</li>
<li>لوحة المعاينة تعرض الغلاف أو الصفحة الأولى (النقر على الغلاف يفتح الكتاب)، وجميع البيانات (العنوان، المؤلف، التصنيف، المجلد، اللغة، الصيغة، الحجم، الناشر، السنة، الردمك، مصدر البيانات، الحالة)، ولوحة منفصلة قابلة للتمرير <b>الوصف والملخص</b> بالنص الكامل.</li>
<li>زر <b>تعديل</b> يحرر عنوان الكتاب المختار ومؤلفه وتصنيفه ومجلده ولغته وناشره وسنة نشره وردمكه ووصفه.</li>
<li><b>جلب البيانات</b>: اختر لغة الكتاب أولاً، ثم تُسأل المصادر واحداً واحداً بترتيب ثابت وتُعرض كل نتيجة لتأكيدك — «تأكيد وحفظ» يثبّتها و«تخطي والبحث في المصدر التالي» ينتقل إلى النتيجة أو المصدر التالي. ترتيب المصادر — الفارسية: Google Books، المكتبة الوطنية الإيرانية، Ketab.ir، نورليب. العربية: Google Books، نورليب، KetabOnline، المكتبة الشاملة، ARUC، Noor-Book، نيل وفرات. اللغات الأخرى: Google Books، Amazon، OpenLibrary، WorldCat. الجلب نفسه متاح داخل نافذة التعديل بزر «جلب البيانات تلقائياً من الويب».</li>
<li><b>OCR</b>: تعرّف ضوئي جماعي على كل صفحات الكتاب المختار وتسجيل النص في الفهرس، مع شريط تقدم وإلغاء.</li>
<li><b>Zotero / RIS</b>: تصدير المكتبة كلها إلى BibTeX أو RIS، واستيراد سجلات BibTeX/RIS.</li>
<li><b>حذف كتاب</b>: يحذف سجل الكتاب المختار من المكتبة.</li>
<li><b>العرض ثلاثي الأبعاد (العرض الرئيسي)</b>: تفتح المكتبة بالعرض ثلاثي الأبعاد؛ أدره بعجلة الفأرة أو بالسحب. الكتب ذات الغلاف تعرض الغلاف الحقيقي على البطاقة، وما لا غلاف له يعرض بطاقة عنوان. نقرة واحدة تختار البطاقة الأمامية وتعرض بياناتها أسفل، ونقرتان تفتحان الكتاب في القارئ. زر العرض يبدّل بين العرضين: في ثلاثي الأبعاد «العرض الجدولي» وفي الجدول «العرض ثلاثي الأبعاد». <b>تعديل</b> و<b>جلب البيانات</b> يعملان في العرض ثلاثي الأبعاد على البطاقة المختارة كما في الجدول تماماً. أولوية الغلاف: غلاف البيانات أولاً، ثم غلاف الكتاب المدمج أو صفحته الأولى، ثم بطاقة العنوان؛ الأغلفة محفوظة حتى لا يبطأ العرض، والغلاف الموجود عند جلب البيانات يظهر في صندوق التأكيد ويُحفظ على البطاقة.</li>
<li>زر <b>الأدوات</b>: <b>جلب البيانات جماعياً</b> (تختار اللغة أولاً؛ تُعالج كتب تلك اللغة فقط وتُملأ الحقول الفارغة فقط، ولا تُستبدل البيانات الموجودة أبداً؛ وتُحفظ نسخة احتياطية من قاعدة البيانات قبل كل تشغيل ويُسجَّل كل حقل يُملأ، وزر <b>التراجع عن آخر تشغيل</b> يعيد تلك الحقول بعينها)، <b>تقرير المكررات</b> (بصمة ملف واحدة، أو ردمك واحد، أو عنوان ومؤلف مطبَّعان واحداً؛ تقرير فقط، لا يُحذف شيء وتبقى طبعات كل الناشرين مع الناشر والسنة)، <b>النسخ الاحتياطي والاستعادة</b> (ملف zip واحد فيه قواعد البيانات وتقدم القراءة والأغلفة والإعدادات؛ الاستعادة تطلب تأكيداً وتحتاج إعادة تشغيل)، <b>إحصاء القراءة</b> (الكتب غير المنتهية مع الصفحة الحالية ومجموع الصفحات وزمن القراءة المسجل والسرعة بالصفحات في الساعة؛ يُسجَّل الزمن والصفحات أثناء فتح الكتاب في القارئ، فالقراءة الأقدم لا بيانات لها بعد)، <b>تصدير الملاحظات</b> إلى PDF وWord، <b>حالة الفهرس</b> (الكتب، المفهرسة، النسبة، صفوف الفهرس)، و<b>API المحلي</b> على <code>127.0.0.1:8765</code> (هذا الحاسوب فقط، لا الإنترنت) بمسارات <code>/search?q=</code>، <code>/books</code>، <code>/book?id=</code>، <code>/notes</code>، <code>/stats</code>، <code>/duplicates</code>، <code>/index</code>، <code>/semantic?q=</code>، <code>/categories</code>، <code>/authors</code>، <code>/recent</code>، <code>/health</code>؛ وإضافات مجلد <code>resources/plugins</code> تستطيع إضافة مسارات.</li>
</ul>

<h2>٢. القارئ</h2>
<ul>
<li>الكتب المفتوحة ألسنة كالمتصفح: زر <b>+</b> يفتح كتاباً آخر في لسان جديد، وعلامة × أعلى يمين اللسان تغلق ذلك الكتاب؛ إغلاق آخر لسان يفرّغ الكتاب تماماً، وإغلاق لسان في الخلفية لا يمس الكتاب الذي تقرأه.</li>
<li>زر <b>فتح كتاب</b> يفتح ملفاً من أي مسار. الصيغ: PDF في عارض الصفحات الثابتة بتمرير متصل للصفحات؛ وEPUB وBOK (الشاملة) وMOBI وAZW3 وDOCX وTXT وMD وHTML في القارئ المتدفق حيث الكتاب كله تمرير واحد متصل.</li>
<li>في الكتب المتدفقة <b>الصفحة</b> هي ارتفاع شاشة واحدة من ذلك التمرير؛ رقم الصفحة ومجموعها يتبعان موضع التمرير لا الفصول. فهرس المحتويات يقفز بالفصول والأقسام.</li>
<li>شريط الأدوات العلوي: <b>القراءة المزدوجة</b> (كتاب ثانٍ بجانب الأول أو فوقه، مع زر إغلاق الكتاب الثاني)، <b>العرض المقسم</b> (صفحتان من كتاب واحد)، <b>حفظ الكتاب</b>، <b>طباعة</b>، زرا <b>من اليمين إلى اليسار / من اليسار إلى اليمين</b> لاتجاه النص وتخطيط الصفحة، <b>استماع</b>، <b>OCR</b> للصفحة، و<b>الذكاء</b>.</li>
<li><b>الاستماع</b> يقرأ النص المحدد أو الصفحة بأصوات عصبية وكشف تلقائي للغة (الفارسية، العربية، العبرية، الإنجليزية)؛ اضغط مجدداً للإيقاف.</li>
<li>الشريط العائم أسفل الصفحة: تكبير وتصغير، ملاءمة <b>العرض</b> أو <b>الارتفاع</b>، مربع رقم الصفحة (اكتب الرقم واضغط مفتاح الإدخال)، الصفحة السابقة والتالية، ووضع <b>التركيز</b>.</li>
<li>شريط الأدوات الجانبي: <b>الصفحات</b> (مصغرات الصفحات)، <b>المخطط</b> (فهرس محتويات الكتاب)، <b>العلامات المرجعية</b>، لوحة إضافات هذا الكتاب (التظليلات، التسطيرات، التحشيات، التعليقات، الملاحظات)، و<b>لقطة الصفحة</b> (تحديد منطقة أو كامل الصفحة؛ تُنسخ الصورة إلى الحافظة).</li>
<li>حدّد نصاً وانقر بالزر الأيمن: تظهر نافذة التحديد نفسها في <b>كل الصيغ</b> — ستة ألوان تظليل، <b>تسطير</b>، <b>تحشية</b>، <b>إضافة تعليق</b>، <b>إضافة ملاحظة</b>، <b>تراجع</b> (يحذف آخر عنصر مضاف من قاعدة البيانات ومن الصفحة)، <b>قراءة النص</b> صوتياً، <b>إضافة إلى المفضلة</b>، <b>إضافة إلى جذاذة البحث</b>، <b>نسخ مع التوثيق الكامل</b>، <b>الذكاء الاصطناعي</b>، و<b>معاينة البوابة</b> (معاينة صفحة مشار إليها دون فقدان موضع القراءة).</li>
<li>شارات التحشية والتعليق والملاحظة تظهر على الصفحة؛ النقر على الشارة يفتح نصها والسحب ينقلها. تمرير المؤشر فوق رقم الحاشية يعاين الحاشية.</li>
<li>لوحة الذكاء الاصطناعي تجيب عن أسئلة حول <b>هذا الكتاب</b> أو <b>كتب متعددة</b> أو <b>كل الكتب</b>. تُسترجع الصفحات ذات الصلة أولاً من فهرس المكتبة (وللكتاب المفتوح غير المفهرس من الكتاب نفسه، بما فيه الصفحة المعروضة)، ويُكتب الجواب من تلك الصفحات فقط: كل ادعاء يحمل إحالة مرقمة مثل [S1]، والنقر على الإحالة — أو على مدخلها في قائمة المصادر تحت الجواب — يقفز إلى ذلك الكتاب وتلك الصفحة. وإن لم يُعثر على نص مرتبط، لا يُرسل السؤال إلى الذكاء الاصطناعي أصلاً. لا يُنشأ Research Pack إلا بطلبك: علّم أي جواب بخيار <b>إضافة هذا الجواب إلى Research Pack</b> تحته، ثم اضغط زر <b>Research Pack</b> — فتُصدَّر الأجوبة المعلَّمة فقط، مع مصادرها الموثقة بالصفحات ومقتطفاتها، في ملف .zip يحوي ملفات Markdown وHTML وJSON. الأجوبة غير المعلَّمة لا تدخل أبداً؛ ومسح المحادثة يمسح الجلسة.</li>
<li>صفحة الكتاب نفسها تبقى بيضاء بنص داكن في كل المظاهر.</li>
<li>قائمة الأدوات العمودية تتبع <b>لغة الكتاب</b>: يميناً للكتب الفارسية والعربية ويساراً للإنجليزية، في كل الصيغ. الروابط داخل الكتب لا تكسر القارئ: روابط الويب تفتح في متصفح النظام والروابط الداخلية تقفز داخل الكتاب. لقطة المنطقة تتيح سحب مستطيل فوق المنطقة المطلوبة بالضبط؛ تُلتقط تلك المنطقة فقط.</li>
</ul>

<h2>٣. استوديو البحث</h2>
<p>في استوديو البحث خمسة مناظر تبدّلها الأزرار في أعلاه:</p>
<ul>
<li><b>الملاحظات والمفضلة</b>: ثلاثة تبويبات فرعية — <b>الملونة</b>، <b>المفضلة</b>، و<b>جذاذات البحث</b>. على كل بطاقة: <b>الانتقال للقارئ</b> (يفتح ذلك الكتاب والصفحة)، <b>نسخ مع التوثيق</b>، <b>التوثيق الأكاديمي (20 نمطاً)</b>، و<b>حذف</b>. وفي هذا المنظر أيضاً <b>إضافة جذاذة يدوياً</b> و<b>تحديث</b>.</li>
<li><b>شبكة ورسم المعرفة</b>: رسم ثنائي الأبعاد للكتب والجذاذات والمفاهيم [[...]] المكتوبة في الملاحظات، بروابط بين كتب التصنيف الواحد، وكل جذاذة وكتابها، وجذاذات الصفحة الواحدة، وروابط المفاهيم. اسحب العقدة بالزر الأيمن لنقلها فتثبت حيث تتركها؛ نقرة يسرى واحدة تعرض صندوق معلوماتها؛ ونقرتان يسريان تذهبان إلى ذلك الكتاب.</li>
<li>زر <b>Obsidian</b>: مزامنة ثنائية الاتجاه مع خزنة Obsidian. اختر مجلد الخزنة مرة واحدة (يُحفظ)؛ يُكتب كل كتاب في <code>Books/</code> وكل جذاذة في <code>Notes/</code> مع رابط [[الكتاب]] وملف فهرس. تعديل نص الجذاذة داخل Obsidian ثم المزامنة مجدداً يعيد التعديل إلى نسكيوم؛ والمزامنة المتكررة تحدّث في الموضع نفسه بلا تكرار ولا تمس شيئاً خارج الخزنة المختارة.</li>
<li><b>التحرير</b>: محرر كتابة بحثية مع لوحة أدلة (التظليلات، المفضلة، التعليقات، الملاحظات، التحشيات، الجذاذات)، إدراج الجذاذة المختارة حاشيةً، إعادة تحميل الأدلة، <b>مقارنة الدعاوى</b> مع إدراج نتيجة المقارنة في النص، و<b>تصدير إلى Word</b>.</li>
<li><b>المكتبات الرقمية</b>: عرض ويب بحثي فيه ٩٧ مصدراً علمياً معتمداً في ٥ فئات؛ ثبّت حتى ٦ مصادر مفضلة، وابحث في المصدر المختار من مربع واحد، وتنقل بأزرار الرجوع والتقدم وإعادة التحميل، وأرسل النص المحدد إلى ملاحظاتك وتحريرك بزر <b>إرسال إلى الملاحظات</b>.</li>
<li><b>الترجمة الذكية</b> (ترجمة أكاديمية على أسلوب Kaman): فتح ملف، اختيار اتجاه الترجمة (الإنجليزية إلى الفارسية، العربية إلى الفارسية، الفارسية إلى الإنجليزية)، الصفحة السابقة والتالية، ترجمة هذه الصفحة أو كل الصفحات، الإيقاف، تصدير الترجمة، والتحقق من تحديث محرك الترجمة. النصان المصدر والهدف يظهران جنباً إلى جنب.</li>
</ul>

<h2>٤. البحث</h2>
<ul>
<li>بحث نصي كامل في الكتب المفهرسة، ومنها الكتب الفارسية والعربية (EPUB وBOK وPDF وTXT وDOCX وHTML). تُطبَّع صور الحروف (ي/ی، ك/ک، ة/ه) والتشكيل والتطويل وأنصاف المسافات، فأي إملاء يجد النص.</li>
<li><b>نطاق البحث</b>: كل الكتب، تصنيف موضوعي (اختيار تصنيف)، كتب متعددة (اختيار عدة كتب من قائمة، مع تحديد الكل/إلغاء الكل)، أو كتاب محدد.</li>
<li><b>طريقة البحث</b>: عبارة دقيقة، كل الكلمات في الصفحة، أو أي كلمة. <b>الطبقة</b>: المتن والحاشية، المتن فقط، أو الحاشية فقط.</li>
<li>خيارا <b>بدون سوابق</b> و<b>بالرسم المجرد</b> يدققان البحث العربي والفارسي.</li>
<li>تظهر النتائج أولاً في <b>أول ١٠ نتائج</b>؛ زر <b>قراءة</b> يفتح النتيجة في القارئ مع تظليل النص المطابق، وزر عرض جميع النتائج ينقل الكل إلى تبويب «جميع النتائج».</li>
</ul>

<h2>٥. جميع النتائج</h2>
<ul>
<li>كل نتائج البحث الأخير في جدول واحد: الكتاب والصفحة والطبقة ومقتطف النص.</li>
<li>زر <b>قراءة</b> يفتح الصف في القارئ، و<b>إضافة إلى المفضلة</b> يحفظ النتيجة المختارة في المفضلة.</li>
</ul>

<h2>٦. دليل الاستخدام</h2>
<ul>
<li>هذا التبويب؛ زر <b>فتح مجلد الكتب</b> في أعلاه يفتح مجلد الكتب في مستكشف الملفات.</li>
</ul>

<h2>٧. الإعدادات</h2>
<ul>
<li><b>لغة الواجهة</b>: الفارسية أو العربية أو الإنجليزية؛ الواجهة كلها تتبع اللغة المختارة وحدها.</li>
<li><b>المظهر</b>: أسود أموليد، فاتح، أزرق فارسي، وسيبيا.</li>
<li><b>موفرو الذكاء الاصطناعي والتبديل التلقائي</b>: اختيار الموفر النشط والرئيسي (Google Gemini، Groq، DeepSeek، Anthropic Claude، OpenAI ChatGPT، Alibaba Qwen، Moonshot Kimi، Ollama المحلي، LM Studio المحلي) وتفعيل التبديل التلقائي للنماذج عند حدود المعدل أو الانقطاع.</li>
<li>لكل موفر: التفعيل في قائمة التبديل التلقائي، اسم النموذج، مفتاح API، وعنوان الخادم، مع زري <b>حفظ</b> و<b>اختبار الاتصال</b>. المفاتيح محفوظة مشفرة على هذا الحاسوب (Windows DPAPI)؛ النماذج المحلية لا تحتاج مفتاحاً.</li>
</ul>
</div>
            """
        else:
            self.browser.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            body = """
<div style="font-family:'Vazirmatn',sans-serif; line-height:1.9; direction:rtl;">
<h1>راهنمای استفاده از نسکیوم</h1>
<p><b>نسکیوم</b> کتابخانه و کتاب‌خوان پژوهشیِ محلی است؛ کتاب‌ها، فیش‌ها و تنظیمات روی رایانهٔ خودتان می‌مانند. برنامه هفت تب دارد: <b>کتابخانه، کتاب‌خوان، میز پژوهش، جستجو، همهٔ نتایج، راهنما، تنظیمات</b>. نوار ناوبری کنار پنجره میان تب‌ها جابه‌جا می‌شود و قابل جمع‌شدن است.</p>

<h2>۱. کتابخانه</h2>
<ul>
<li>فایل‌های کتاب را در پوشهٔ <code>resources/books</code> بگذارید (دکمهٔ <b>باز کردن پوشه</b> همین پوشه را باز می‌کند) و <b>بروزرسانی</b> را بزنید تا پوشه اسکن شود؛ رکورد فایل‌های حذف‌شده از جدول پاک می‌شود و نمایه‌سازی متن کتاب‌های تازه در پس‌زمینه انجام می‌شود. در اولین اجرا، یک دیالوگ راهنما همین را توضیح می‌دهد و مسیر پوشهٔ کتاب‌ها را نشان می‌دهد.</li>
<li>جدول کتاب‌ها ستون‌های ردیف، عنوان، مؤلف، دسته‌بندی، زبان، نوع فایل، اندازه و وضعیت دارد. با یک کلیک کتاب انتخاب و مشخصاتش پایین جدول نمایش داده می‌شود؛ با دو کلیک کتاب در کتاب‌خوان باز می‌شود. چند کتاب را هم‌زمان می‌توان انتخاب کرد.</li>
<li>فیلترها: <b>دسته‌بندی موضوعی، فرمت فایل، زبان، و مجموعه‌های هوشمند</b> (همهٔ مجموعه‌ها، کتاب‌های دارای یادداشت و فیش، تازه‌افزوده‌شده). <b>کادر جستجو</b> در همان ردیف، هم‌زمان با تایپ بر اساس نام کتاب و نویسنده فیلتر می‌کند، هم در نمای جدولی و هم در کاروسل سه‌بعدی؛ تفاوت حروف عربی و فارسی و اعراب نادیده گرفته می‌شود. پاک‌کردن کادر فهرست کامل را برمی‌گرداند.</li>
<li>پنل پیش‌نمایش: جلد یا صفحهٔ اول کتاب (با کلیک روی جلد کتاب باز می‌شود)، همهٔ مشخصات (عنوان، مؤلف، دسته‌بندی، جلد، زبان، فرمت، اندازه، ناشر، سال، شابک، منبع فراداده، وضعیت) و بخش جدا و اسکرول‌دار <b>توضیحات و چکیده</b> با متن کامل.</li>
<li><b>ویرایش</b>: اصلاح عنوان، مؤلف، دسته‌بندی، شمارهٔ جلد، زبان، ناشر، سال انتشار، شابک و توضیحات کتاب انتخابی.</li>
<li><b>دریافت فراداده</b>: اول زبان کتاب را انتخاب می‌کنید، بعد منابع با ترتیب ثابت یکی‌یکی پرسیده می‌شوند و هر نتیجه برای تأیید شما نمایش داده می‌شود؛ «تأیید و ذخیره» آن را ثبت می‌کند و «رد و جستجو در منبع بعدی» سراغ نتیجه یا منبع بعدی می‌رود. ترتیب منابع — فارسی: Google Books، کتابخانهٔ ملی ایران، Ketab.ir، نورلایب. عربی: Google Books، نورلایب، KetabOnline، کتابخانهٔ شامله، ARUC، Noor-Book، نیل‌وفرات. زبان‌های دیگر: Google Books، Amazon، OpenLibrary، WorldCat. همین استخراج از داخل پنجرهٔ ویرایش هم با دکمهٔ «استخراج خودکار مشخصات از وب» انجام می‌شود.</li>
<li><b>OCR</b>: اجرای OCR دسته‌ای روی همهٔ صفحات کتاب انتخابی و ثبت متن در نمایه، با نوار پیشرفت و امکان لغو.</li>
<li><b>Zotero / RIS</b>: خروجی کل کتابخانه به BibTeX یا RIS و ورود رکوردهای BibTeX/RIS.</li>
<li><b>حذف کتاب</b>: حذف رکورد کتاب انتخابی از کتابخانه.</li>
<li><b>کاروسل سه‌بعدی (نمای اصلی)</b>: کتابخانه با نمای سه‌بعدی باز می‌شود؛ با چرخ موش یا کشیدن آن را بچرخانید. کتاب‌های دارای جلد، تصویر واقعی جلد را روی کارت دارند و بی‌جلدها کارت عنوان. یک کلیک کارت جلو را انتخاب و مشخصاتش را پایین نمایش می‌دهد؛ دو کلیک کتاب را در کتاب‌خوان باز می‌کند. دکمهٔ نما میان کاروسل و جدول جابه‌جا می‌شود: در نمای سه‌بعدی «نمایش جدولی» و در نمای جدولی «نمایش سه‌بعدی» نوشته شده است. <b>ویرایش</b> و <b>دریافت فراداده</b> در نمای سه‌بعدی دقیقاً مانند جدول روی کارت انتخابی کار می‌کنند. اولویت تصویر جلد: اول جلد فراداده، بعد جلد درون کتاب یا صفحهٔ اول، بعد کارت عنوان؛ جلدها ذخیره می‌شوند تا کاروسل کند نشود و جلد یافت‌شده در دریافت فراداده در باکس تأیید دیده و روی کارت ذخیره می‌شود.</li>
<li>دکمهٔ <b>ابزارها</b>: <b>فرادادهٔ دسته‌ای</b> (اول زبان را شما انتخاب می‌کنید؛ فقط کتاب‌های همان زبان پردازش می‌شوند و فقط فیلدهای خالی پر می‌شوند، فرادادهٔ موجود هرگز بازنویسی نمی‌شود؛ پیش از هر اجرا از پایگاه نسخهٔ پشتیبان گرفته و هر فیلد پرشده ثبت می‌شود و دکمهٔ <b>برگشت آخرین اجرا</b> دقیقاً همان فیلدها را برمی‌گرداند)، <b>گزارش تکراری‌ها</b> (هش یکسان فایل، شابک یکسان، یا عنوان و مؤلف نرمال‌شدهٔ یکسان؛ فقط گزارش است، چیزی حذف نمی‌شود و چاپ همهٔ ناشران با نام ناشر و سال می‌ماند)، <b>پشتیبان‌گیری و بازیابی</b> (یک فایل zip شامل پایگاه‌ها، پیشرفت مطالعه، جلدها و تنظیمات؛ بازیابی تأیید می‌خواهد و نیازمند راه‌اندازی دوباره است)، <b>آمار مطالعه</b> (کتاب‌های ناتمام با صفحهٔ فعلی و کل صفحات، زمان مطالعهٔ ثبت‌شده و سرعت بر حسب صفحه در ساعت؛ زمان و صفحه‌ها هنگام باز بودن کتاب در کتاب‌خوان ثبت می‌شوند، پس مطالعه‌های قبلی هنوز داده‌ای ندارند)، <b>خروجی یادداشت‌ها</b> به PDF و Word، <b>وضعیت نمایه</b> (تعداد کتاب، کتاب‌های نمایه‌شده، درصد و ردیف‌های نمایه) و <b>API محلی</b> روی <code>127.0.0.1:8765</code> (فقط همین رایانه، نه اینترنت) با مسیرهای <code>/search?q=</code>، <code>/books</code>، <code>/book?id=</code>، <code>/notes</code>، <code>/stats</code>، <code>/duplicates</code>، <code>/index</code>، <code>/semantic?q=</code>، <code>/categories</code>، <code>/authors</code>، <code>/recent</code>، <code>/health</code>؛ افزونه‌های پوشهٔ <code>resources/plugins</code> می‌توانند مسیر تازه اضافه کنند.</li>
</ul>

<h2>۲. کتاب‌خوان</h2>
<ul>
<li>کتاب‌های باز برگه‌های مرورگری‌اند: دکمهٔ <b>+</b> کتاب تازه در برگهٔ جدید باز می‌کند و ضربدر بالای سمت راست هر برگه همان کتاب را می‌بندد؛ بستن آخرین برگه کتاب را کامل تخلیه می‌کند و بستن برگهٔ پس‌زمینه کتاب در حال مطالعه را دست نمی‌زند.</li>
<li><b>باز کردن کتاب</b> فایل را از هر مسیری باز می‌کند. فرمت‌ها: PDF در نمایشگر صفحهٔ ثابت و اسکرول پیوستهٔ صفحات؛ EPUB و BOK (شامله) و MOBI و AZW3 و DOCX و TXT و MD و HTML در کتاب‌خوان جریان که کل کتاب یک اسکرول پیوسته است.</li>
<li>در کتاب‌های جریان هر <b>صفحه</b> به اندازهٔ ارتفاع یک صفحه‌نمایش از اسکرول است؛ شمارهٔ صفحه و مجموع آن از موقعیت اسکرول حساب می‌شود، نه از فصل‌ها. فهرست مطالب همچنان با فصل و بخش می‌پرد.</li>
<li>نوار ابزار بالا: <b>مطالعهٔ همزمان</b> (کتاب دوم کنار یا بالای کتاب اول، با دکمهٔ بستن کتاب دوم)، <b>نمای دوگانه</b> (دو صفحه از یک کتاب)، <b>ذخیرهٔ کتاب</b>، <b>چاپ</b>، دکمه‌های <b>راست‌به‌چپ / چپ‌به‌راست</b> برای جهت متن و چیدمان صفحه، <b>روخوانی</b>، <b>OCR</b> صفحه و <b>هوش مصنوعی</b>.</li>
<li><b>روخوانی</b> متن انتخابی یا صفحه را با صدای عصبی و تشخیص خودکار زبان (فارسی، عربی، عبری، انگلیسی) می‌خواند؛ فشردن دوباره آن را متوقف می‌کند.</li>
<li>نوار شناور پایین صفحه: بزرگ‌نمایی و کوچک‌نمایی، تنظیم با <b>عرض</b> یا <b>ارتفاع</b> صفحه، کادر شمارهٔ صفحه (عدد را بنویسید و ورود بزنید)، صفحهٔ قبل و بعد، و حالت <b>تمرکز</b>.</li>
<li>نوار کناری ابزارها: <b>صفحات</b> (بندانگشتی صفحات)، <b>سرفصل‌ها</b> (فهرست مطالب کتاب)، <b>نشانه‌ها</b>، پنل افزوده‌های همین کتاب (رنگی‌شده‌ها، زیرخط‌ها، حاشیه‌ها، دیدگاه‌ها، یادداشت‌ها) و <b>عکس از صفحه</b> (برش ناحیهٔ دلخواه یا عکس از کل صفحه؛ تصویر در کلیپ‌بورد کپی می‌شود).</li>
<li>انتخاب متن و راست‌کلیک در <b>همهٔ فرمت‌ها</b> همان پنجرهٔ انتخاب را باز می‌کند: شش رنگ هایلایت، <b>زیرخط کشیدن</b>، <b>حاشیه‌نویسی</b>، <b>افزودن دیدگاه</b>، <b>افزودن یادداشت</b>، <b>بازگشت</b> (حذف آخرین مورد افزوده‌شده، هم از پایگاه و هم از روی صفحه)، <b>خواندن متن</b> با صدا، <b>افزودن به برگزیده‌ها</b>، <b>افزودن به فیش پژوهشی</b>، <b>کپی با مشخصات کامل</b> (متن همراه ارجاع کتاب و صفحه)، <b>هوش مصنوعی</b> و <b>پیش‌نمایش پرتال</b> (پیش‌نمایش صفحهٔ ارجاع‌شده بدون از دست دادن جای مطالعه).</li>
<li>نشان‌های حاشیه، دیدگاه و یادداشت روی صفحه دیده می‌شوند؛ با کلیک روی نشان متن آن باز می‌شود و با کشیدن جابه‌جا می‌شود. نگه‌داشتن نشانگر روی شمارهٔ پانوشت، پیش‌نمایش پانوشت را نشان می‌دهد.</li>
<li>پنل هوش مصنوعی: پرسش دربارهٔ <b>این کتاب</b>، <b>چند کتاب</b> انتخابی یا <b>همهٔ کتاب‌ها</b>. نخست صفحه‌های مرتبط از نمایهٔ کتابخانه بازیابی می‌شوند (برای کتاب بازِ نمایه‌نشده از خود کتاب، همراه صفحهٔ روی نمایشگر) و پاسخ فقط بر پایهٔ همان صفحه‌ها نوشته می‌شود: هر ادعا ارجاع شماره‌دار دارد، مانند [S1]، و کلیک روی ارجاع — یا روی مدخل آن در فهرست منابع زیر پاسخ — به همان کتاب و صفحه می‌پرد. اگر هیچ متن مرتبطی یافت نشود، پرسش اصلاً به هوش مصنوعی فرستاده نمی‌شود. Research Pack فقط وقتی خودت بخواهی تولید می‌شود: هر پاسخ را با گزینهٔ <b>افزودن این پاسخ به Research Pack</b> زیر همان پاسخ علامت بزن، بعد دکمهٔ <b>Research Pack</b> را بزن — فقط پاسخ‌های علامت‌خورده، همراه منابع مستند به صفحه و گزیدهٔ متن‌ها، در یک فایل .zip شامل فایل‌های Markdown وHTML وJSON خروجی داده می‌شوند. پاسخ‌های علامت‌نخورده هرگز وارد بسته نمی‌شوند؛ پاک کردن گفتگو، نشست را هم پاک می‌کند.</li>
<li>خود صفحهٔ کتاب در همهٔ تم‌ها سفید با متن تیره می‌ماند.</li>
<li>منوی عمودی ابزارها تابع <b>زبان کتاب</b> است: برای کتاب فارسی و عربی سمت راست و برای کتاب انگلیسی سمت چپ، در همهٔ فرمت‌ها. هایپرلینک‌های داخل کتاب کتاب‌خوان را خراب نمی‌کنند: لینک‌های وب در مرورگر سیستم باز می‌شوند و لینک‌های داخلی داخل کتاب می‌پرند. اسکرین‌شات برش ناحیه با کشیدن مستطیل روی همان ناحیهٔ دلخواه گرفته می‌شود؛ فقط همان ناحیه ثبت می‌شود.</li>
</ul>

<h2>۳. میز پژوهش</h2>
<p>میز پژوهش پنج نما دارد که با دکمه‌های بالای آن عوض می‌شوند:</p>
<ul>
<li><b>یادداشت‌ها و برگزیده‌ها</b>: سه زیرتب <b>رنگی‌شده</b>، <b>برگزیده</b> و <b>فیش پژوهشی</b>. روی هر کارت: <b>پرش به کتاب‌خوان</b> (باز کردن همان کتاب و صفحه)، <b>کپی با مشخصات</b>، <b>ارجاع علمی (۲۰ شیوه)</b> برای ساخت ارجاع در بیست شیوهٔ علمی، و <b>حذف</b>. دکمه‌های <b>افزودن فیش دستی</b> و <b>بروزرسانی</b> هم در همین نماست.</li>
<li><b>شبکه و گراف دانش</b>: گراف دوبعدی کتاب‌ها، فیش‌ها و مفهوم‌های [[...]] نوشته‌شده در یادداشت‌ها، با پیوند میان کتاب‌های هم‌دسته، هر فیش و کتابش، فیش‌های یک صفحه و پیوندهای مفهومی. گره را با کلیک راست بکشید و جابه‌جا کنید؛ در جای جدید ثابت می‌ماند. یک کلیک چپ اطلاعاتش را در باکس نشان می‌دهد و دو کلیک چپ به همان کتاب می‌رود.</li>
<li>دکمهٔ <b>Obsidian</b>: همگام‌سازی دوطرفه با خزانهٔ Obsidian. پوشهٔ خزانه را یک بار انتخاب کنید (به یاد می‌ماند)؛ هر کتاب در پوشهٔ <code>Books/</code> و هر فیش در پوشهٔ <code>Notes/</code> با پیوند [[کتاب]] و یک فایل نمایه نوشته می‌شود. ویرایش متن فیش در Obsidian و همگام‌سازی دوباره، ویرایش را به نسکیوم برمی‌گرداند؛ همگام‌سازی دوباره در همان جا به‌روز می‌کند، تکراری نمی‌سازد و بیرون خزانهٔ انتخابی چیزی را دست نمی‌زند.</li>
<li><b>نگارش</b>: ویرایشگر متن پژوهشی با پنل شواهد (هایلایت، برگزیده، دیدگاه، یادداشت، حاشیه، فیش‌ها)، درج فیش انتخابی به عنوان پانویس، بارگذاری مجدد شواهد، <b>مقایسهٔ تطبیقی ادعاها</b> و درج نتیجهٔ مقایسه در متن، و <b>صادرات به Word</b>.</li>
<li><b>کتابخانه‌های آنلاین</b>: وب‌ویو پژوهشی با ۹۷ منبع علمی مصوب در ۵ دسته؛ حداکثر ۶ منبع را سنجاق کنید، از یک کادر در منبع انتخابی جستجو کنید، با دکمه‌های بازگشت/جلو/بارگذاری مجدد در صفحات حرکت کنید و متن انتخابی را با <b>ارسال به یادداشت‌ها</b> به فیش و نگارش بفرستید.</li>
<li><b>ترجمهٔ هوشمند</b> (ترجمهٔ دانشگاهی به سبک Kaman): باز کردن فایل، جهت ترجمه (انگلیسی به فارسی، عربی به فارسی، فارسی به انگلیسی)، صفحهٔ قبل و بعد، ترجمهٔ همین صفحه یا همهٔ صفحات، توقف، خروجی گرفتن از ترجمه و بررسی به‌روزرسانی موتور ترجمه. متن مبدأ و مقصد کنار هم دیده می‌شوند.</li>
</ul>

<h2>۴. جستجو</h2>
<ul>
<li>جستجوی متن کامل در کتاب‌های ایندکس‌شده، از جمله کتاب‌های فارسی و عربی (EPUB و BOK و PDF و TXT و DOCX و HTML). صورت‌های حروف (ي/ی، ك/ک، ة/ه)، اعراب، کشیدگی و نیم‌فاصله نرمال می‌شوند، پس هر دو املا متن را پیدا می‌کند.</li>
<li><b>محدودهٔ جستجو</b>: همهٔ کتاب‌ها، موضوع خاص (انتخاب دسته‌بندی)، چند کتاب (انتخاب چند کتاب از فهرست، با تیک زدن همه/لغو همه) یا یک کتاب مشخص.</li>
<li><b>حالت جستجو</b>: عبارت دقیق، تمام کلمات در صفحه، یا هر یک از کلمات. <b>بخش</b>: متن و پاورقی، فقط متن، یا فقط پاورقی.</li>
<li>گزینه‌های <b>حذف سوابق (بدون پیشوند)</b> و <b>چشم‌پوشی از اعراب/نقطه</b> (رسم مجرد) برای جستجوی دقیق‌تر عربی و فارسی.</li>
<li>نتیجه‌ها اول در بخش <b>۱۰ نتیجهٔ اول</b> دیده می‌شوند؛ دکمهٔ <b>مطالعه</b> هر نتیجه را در کتاب‌خوان با هایلایت متن منطبق باز می‌کند و دکمهٔ مشاهدهٔ تمام نتایج، همه را به تب «همهٔ نتایج» می‌برد.</li>
</ul>

<h2>۵. همهٔ نتایج</h2>
<ul>
<li>همهٔ یافته‌های آخرین جستجو در یک جدول: کتاب، صفحه، بخش و گزیدهٔ متن.</li>
<li>دکمهٔ <b>مطالعه</b> هر ردیف را در کتاب‌خوان باز می‌کند و <b>افزودن به برگزیده‌ها</b> نتیجهٔ انتخابی را به برگزیده‌ها اضافه می‌کند.</li>
</ul>

<h2>۶. راهنما</h2>
<ul>
<li>همین تب؛ دکمهٔ <b>باز کردن پوشهٔ کتاب‌ها</b> در بالای آن پوشهٔ کتاب‌ها را در فایل‌اکسپلورر باز می‌کند.</li>
</ul>

<h2>۷. تنظیمات</h2>
<ul>
<li><b>زبان رابط کاربری</b>: فارسی، عربی یا انگلیسی؛ کل رابط تک‌زبانه از زبان انتخابی پیروی می‌کند.</li>
<li><b>تم</b>: مشکی امولد، روشن، آبی فارسی و سپیا.</li>
<li><b>حساب‌های هوش مصنوعی و چرخش خودکار</b>: انتخاب ارائه‌دهندهٔ پیش‌فرض و فعال (Google Gemini، Groq، DeepSeek، Anthropic Claude، OpenAI ChatGPT، Alibaba Qwen، Moonshot Kimi، Ollama محلی، LM Studio محلی) و فعال‌سازی چرخش خودکار مدل‌ها هنگام محدودیت نرخ یا قطعی.</li>
<li>برای هر ارائه‌دهنده: فعال بودن در صف چرخش خودکار، نام مدل، کلید API و نشانی سرور، با دکمه‌های <b>ذخیره</b> و <b>تست اتصال</b>. کلیدها رمزنگاری‌شده روی همین رایانه ذخیره می‌شوند (Windows DPAPI) و برای مدل‌های محلی کلید لازم نیست.</li>
</ul>
</div>
            """
        self.browser.setHtml(css + body)
