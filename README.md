# Naskium

[فارسی](README.fa.md) · [العربية](README.ar.md)

Naskium is a personal library application for very large collections — designed
for libraries of tens of thousands of volumes. It keeps your books, notes,
highlights and reading progress on your own computer, in Persian,
Arabic and English.

![3D carousel](docs/screenshots/1_carousel.webp)

![Library table](docs/screenshots/2_research.webp)

![Reader](docs/screenshots/3_languages.webp)

## Features

- **3D carousel library view** that stays fast at 60,000 volumes, plus a
  classic table view; one-click select, double-click to open.
- **Whole-library full-text search** across every indexed book, with results
  grouped by book and page.
- **Reader** for PDF, EPUB, BOK, MOBI, DOCX, DOC, TXT, Markdown, DjVu and AZW3,
  with whole-book smooth scrolling for reflowable formats, highlights, notes
  and undo.
- **Notes** linked to the exact book and page, with a knowledge
  graph and Obsidian vault sync.
- **Metadata in Persian, Arabic and English** from online sources, single-book
  or batch (you choose the language first; only empty fields are filled, and
  a batch can be undone).
- **Page-cited AI answers**: ask about one book, several, or the whole
  library; every claim cites its source page, and you can export a Research
  Pack (Markdown/HTML/JSON) of the answers you mark.
- **Tools**: duplicate report (all editions are kept), backup and restore,
  reading statistics, notes export to PDF/Word, index status, and a local
  API for plugins.
- **First-run guide** that explains where to put your books and how to refresh
  the library.
- Monolingual interface in Persian, Arabic or English.

## Install and run

**Windows:** download `Naskium.zip` from the Releases page, extract it, put
your book files in `resources\books` beside `Naskium.exe` (subfolders are
scanned recursively), run the program, and press **Refresh** on first launch.

**Linux (x86_64):** download `Naskium-linux-x86_64.tar.gz`, extract it and
run `Naskium/Naskium`. Books go in `~/.local/share/Naskium/resources/books`.
A normal desktop install provides the needed system libraries (including
libEGL); minimal installs may need `libegl1`.

**macOS:** download `Naskium-macos-arm64.zip` (Apple Silicon) or
`Naskium-macos-x86_64.zip` (Intel), extract it and move `Naskium.app` to
Applications. Books go in
`~/Library/Application Support/Naskium/resources/books`. The app is not
signed with an Apple Developer ID, so on first launch right-click it and
choose **Open** to allow it.

Supported formats: PDF, EPUB, BOK, MOBI, DOCX, DOC, TXT, Markdown, DjVu, AZW3.

## Build from source

```powershell
pip install -r requirements.txt
python run.py
```

To build the executable: `python -m PyInstaller naskium.spec --noconfirm`.

## License

Naskium is free software under the GNU General Public License v3.0 (GPL-3.0):
you may use and modify it, and modified versions must be published with source
under the same license. See [LICENSE](LICENSE).

## Credits

- Dr Mishari Aldulimi ([@MishariAldulimi](https://x.com/MishariAldulimi) on X):
  his project was used only in the search section of Naskium.
- The academic translation engine follows the pattern of the Kaman AI
  translator.
