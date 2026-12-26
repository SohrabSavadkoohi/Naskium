"""Split from features_extra.py; behavior unchanged."""
from .api import API, _Api
from .backup import make_backup, restore_backup
from .batch_metadata import batch_metadata, undo_last_batch
from .common import LANGS, _books, _norm
from .dialog import ToolsDialog
from .duplicates import find_duplicates
from .export_notes import _notes_text, export_notes_docx, export_notes_pdf
from .index_search import index_status, semantic_search
from .stats import reading_stats

__all__ = ["API", "_Api", "LANGS", "ToolsDialog", "_books", "_norm",
           "_notes_text", "batch_metadata", "export_notes_docx",
           "export_notes_pdf", "find_duplicates", "index_status",
           "make_backup", "reading_stats", "restore_backup",
           "semantic_search", "undo_last_batch"]
