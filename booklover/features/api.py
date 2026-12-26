"""Split from features_extra.py; behavior unchanged."""
import json, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from ..core import db
from ..core.common_paths import get_resources_dir
from .common import _books
from .duplicates import find_duplicates
from .index_search import index_status, semantic_search
from .stats import reading_stats


class _Api:
    def __init__(self):
        self.server = None
        self.routes = {}

    def route(self, path, fn):
        self.routes[path] = fn

    def start(self):
        api = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                u = urlparse(self.path)
                q = parse_qs(u.query).get("q", [""])[0]
                if u.path == "/search":
                    data = [{"id": b["id"], "title": b.get("title"),
                             "author": b.get("author")}
                            for b in semantic_search(q)]
                elif u.path == "/books":
                    data = [{"id": b["id"], "title": b.get("title"),
                             "author": b.get("author"), "lang": b.get("lang"),
                             "publisher": b.get("publisher"), "year": b.get("year")}
                            for b in _books()]
                elif u.path == "/notes":
                    data = db.get_curated_items()
                elif u.path == "/book":
                    bid = parse_qs(u.query).get("id", [""])[0]
                    data = next((b for b in _books() if str(b["id"]) == bid), {})
                elif u.path == "/stats":
                    data = reading_stats()
                elif u.path == "/duplicates":
                    data = find_duplicates()
                elif u.path == "/index":
                    data = index_status()
                elif u.path == "/semantic":
                    data = [{"id": b["id"], "title": b.get("title"),
                             "author": b.get("author")} for b in semantic_search(q)]
                elif u.path == "/categories":
                    data = sorted({b.get("category") for b in _books() if b.get("category")})
                elif u.path == "/authors":
                    data = sorted({b.get("author") for b in _books() if b.get("author")})
                elif u.path == "/recent":
                    data = [{"id": b["id"], "title": b.get("title")}
                            for b in _books()[-20:]][::-1]
                elif u.path == "/health":
                    data = {"ok": True, "books": len(_books())}
                elif u.path in api.routes:
                    data = api.routes[u.path](q)
                else:
                    self.send_response(404); self.end_headers(); return
                body = json.dumps(data, ensure_ascii=False, default=str).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 8765), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.load_plugins()

    def load_plugins(self):
        folder = get_resources_dir() / "plugins"
        folder.mkdir(exist_ok=True)
        for p in sorted(folder.glob("*.py")):
            try:
                ns = {}
                exec(compile(p.read_text(encoding="utf-8"), str(p), "exec"), ns)
                if callable(ns.get("register")):
                    ns["register"](self)
            except Exception:
                pass

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server = None


API = _Api()
