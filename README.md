# Naskium

[فارسی](README.fa.md) · [العربية](README.ar.md)

Naskium is a personal library application for very large collections — designed
for libraries of tens of thousands of volumes. It keeps your books, fiches
(notes), highlights and reading progress on your own computer, in Persian,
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
- **Fiches and notes** linked to the exact book and page, with a knowledge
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

1. Download `Naskium.exe` from the Releases page.
2. Put your book files in the `resources\books` folder beside the program
   file. Subfolders are fine; they are scanned recursively.
3. Run the program. On first launch a guide dialog opens; press **Refresh**
   to index your books.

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
