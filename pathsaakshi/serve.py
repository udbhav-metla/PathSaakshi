"""Local server for the PathSaakshi web front end (web/dist) and its data API.

    python -m pathsaakshi.serve            -> http://127.0.0.1:8600

Binds to 127.0.0.1 only: the DPR never leaves this machine.
  GET  /api/result                         findings.json (runs the review if missing)
  GET  /api/evidence?doc=&page=&needle=    PNG crop of the cited page, value highlighted
  GET  /api/excel?doc=&sheet=&row=         cited workbook row with two rows either side
  GET  /api/decisions | POST /api/decisions {id, decision, remarks}
  POST /api/run                            re-run the full review
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
from functools import lru_cache
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import openpyxl

from .corpus import Corpus
from .pipeline import run

ROOT = Path(__file__).resolve().parents[1]
DATA, OUT, DIST = ROOT / "data", ROOT / "output", ROOT / "web" / "dist"
DECISIONS = OUT / "officer_decisions.json"
OPTIONS = {"Pending", "Accepted", "Accepted with modification", "Rejected (not an issue)"}
_lock = threading.Lock()


@lru_cache(maxsize=1)
def corpus() -> Corpus:
    return Corpus(DATA)


@lru_cache(maxsize=16)
def sheet_values(path: str, sheet: str) -> list:
    # opening a large workbook takes seconds, so each sheet is read once and kept
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return [list(r) for r in wb[sheet].iter_rows(values_only=True)]
    finally:
        wb.close()


@lru_cache(maxsize=256)
def evidence_png(doc: str, page: int, needle: str):
    return corpus().render_evidence(doc, page, needle)


def excel_rows(path: str, sheet: str, row: int, around: int = 2) -> dict:
    values = sheet_values(path, sheet)
    lo = max(1, row - around)
    rows = []
    for i, r in enumerate(values[lo - 1:row + around], start=lo):
        vals = list(r)
        while vals and vals[-1] is None:
            vals.pop()
        rows.append(dict(row=i, cited=i == row, cells=["" if v is None else str(v)[:28] for v in vals[:14]]))
    return dict(sheet=sheet.strip(), rows=rows)


def result() -> dict:
    f = OUT / "findings.json"
    if not f.exists():
        run(DATA, OUT, verbose=False)
    return json.loads(f.read_text(encoding="utf-8"))


def decisions() -> dict:
    return json.loads(DECISIONS.read_text(encoding="utf-8")) if DECISIONS.exists() else {}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(DIST), **kw)

    def log_message(self, *a):
        pass

    def end_headers(self):
        # built assets carry a content hash in their name, so they never change; everything else is revalidated
        self.send_header("Cache-Control", "public, max-age=31536000, immutable" if self.path.startswith("/assets/") else "no-cache")
        super().end_headers()

    def _send(self, body: bytes, ctype: str, code: int = 200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200):
        self._send(json.dumps(obj).encode("utf-8"), "application/json", code)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path == "/api/result":
                return self._json(result())
            if u.path == "/api/decisions":
                return self._json(decisions())
            if u.path == "/api/evidence":
                c = corpus()
                doc = q.get("doc", "")
                if doc not in c.paths or not str(c.paths[doc]).lower().endswith(".pdf"):
                    return self._json({"error": "unknown document"}, 404)
                png = evidence_png(doc, int(q.get("page", "0")), q.get("needle", "")[:60])
                return self._send(png, "image/png") if png else self._json({"error": "no page"}, 404)
            if u.path == "/api/excel":
                c = corpus()
                doc = q.get("doc", "")
                if doc not in ("COST", "CURVE") or doc not in c.paths:
                    return self._json({"error": "unknown workbook"}, 404)
                return self._json(excel_rows(str(c.paths[doc]), q["sheet"], int(q["row"])))
        except (KeyError, ValueError) as ex:
            return self._json({"error": str(ex)}, 400)
        return super().do_GET()

    def do_POST(self):
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length", "0") or 0)
        body = json.loads(self.rfile.read(min(n, 20000)) or b"{}")
        if u.path == "/api/decisions":
            if body.get("decision") not in OPTIONS or not isinstance(body.get("id"), str):
                return self._json({"error": "bad decision"}, 400)
            with _lock:  # one writer at a time so no decision is lost
                d = decisions()
                d[body["id"]] = dict(decision=body["decision"], remarks=str(body.get("remarks", ""))[:2000],
                                     at=time.strftime("%Y-%m-%d %H:%M"))
                OUT.mkdir(exist_ok=True)
                DECISIONS.write_text(json.dumps(d, indent=1), encoding="utf-8")
            return self._json(d)
        if u.path == "/api/run":
            with _lock:
                run(DATA, OUT, verbose=False)
            return self._json(result())
        return self._json({"error": "not found"}, 404)


def warm():
    """Read the documents and every workbook sheet the observations cite, before the first click."""
    try:
        c = corpus()
        for f in result()["findings"]:
            for e in f["evidence"]:
                m = re.match(r"^(.+?)!(?:row\s*(\d+)|[A-Z]+(\d+))", e.get("locator") or "")
                if m and e["doc"] in ("COST", "CURVE") and e["doc"] in c.paths:
                    sheet_values(str(c.paths[e["doc"]]), m.group(1))
    except Exception as ex:  # warming is only a head start; requests still work without it
        print("warm-up skipped:", ex, flush=True)


def main(port: int = 8600):
    threading.Thread(target=warm, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"PathSaakshi on http://127.0.0.1:{port}  (Ctrl+C to stop)", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8600)
