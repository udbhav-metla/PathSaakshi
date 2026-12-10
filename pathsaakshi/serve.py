"""Server for the PathSaakshi web front end (web/dist) and its data API.

    python -m pathsaakshi.serve            -> http://127.0.0.1:8600, reviews the package in ./data

Locally it binds to 127.0.0.1, so the DPR never leaves the machine. Hosted (HOST=0.0.0.0, see Dockerfile)
each visitor uploads a package as a zip; it is reviewed in its own folder and deleted after JOB_HOURS.
Every API call takes an optional ?job=<id>; without one it uses ./data and ./output.
  POST /api/upload  (body: the zip)       review a package, returns {job}
  GET  /api/result                         findings.json (runs the review if missing)
  GET  /api/evidence?doc=&page=&needle=    PNG crop of the cited page, value highlighted
  GET  /api/excel?doc=&sheet=&row=         cited workbook row with two rows either side
  GET  /api/decisions | POST /api/decisions {id, decision, remarks}
  POST /api/run                            re-run the full review
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import sys
import tempfile
import threading
import time
import zipfile
from functools import lru_cache
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import openpyxl

from .corpus import Corpus
from .pipeline import run

ROOT = Path(__file__).resolve().parents[1]
DATA, OUT, DIST = ROOT / "data", ROOT / "output", ROOT / "web" / "dist"
JOBS = Path(os.environ.get("JOBS_DIR", Path(tempfile.gettempdir()) / "pathsaakshi-jobs"))
JOB_HOURS = 24
UPLOAD_MAX = 1024 * 2**20          # the zip as sent
UNPACKED_MAX = 1536 * 2**20       # its documents once unpacked (guards against zip bombs)
KEEP = {".pdf", ".xlsx", ".xlsm", ".kmz"}
OPTIONS = {"Pending", "Accepted", "Accepted with modification", "Rejected (not an issue)"}
_lock = threading.Lock()
_review = threading.Semaphore(1)  # one review at a time keeps memory bounded on a small host


class NoPackage(Exception):
    pass


def place(job: str | None) -> tuple[Path, Path]:
    """(data folder, output folder) for a job, or the local ./data and ./output."""
    if not job:
        return DATA, OUT
    if not re.fullmatch(r"[0-9a-f]{16}", job) or not (JOBS / job).is_dir():
        raise NoPackage("unknown or expired review")
    return JOBS / job / "data", JOBS / job / "output"


@lru_cache(maxsize=4)
def corpus(data: Path) -> Corpus:
    return Corpus(data)


@lru_cache(maxsize=16)
def sheet_values(path: str, sheet: str) -> list:
    # opening a large workbook takes seconds, so each sheet is read once and kept
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return [list(r) for r in wb[sheet].iter_rows(values_only=True)]
    finally:
        wb.close()


@lru_cache(maxsize=256)
def evidence_png(data: Path, doc: str, page: int, needle: str):
    return corpus(data).render_evidence(doc, page, needle)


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


def result(job: str | None = None) -> dict:
    data, out = place(job)
    f = out / "findings.json"
    if not f.exists():
        if not data.is_dir():
            raise NoPackage("no DPR package loaded")
        with _review:
            run(data, out, verbose=False)
    return json.loads(f.read_text(encoding="utf-8"))


def decisions(job: str | None = None) -> dict:
    f = place(job)[1] / "officer_decisions.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def unpack(zip_path: Path, data: Path) -> int:
    """Copy the package documents out of the zip, flattened by file name so no path can escape `data`."""
    data.mkdir(parents=True)
    total = n = 0
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            name = Path(info.filename.replace("\\", "/")).name
            if info.is_dir() or Path(name).suffix.lower() not in KEEP or name.startswith("."):
                continue
            with z.open(info) as src, open(data / name, "wb") as dst:
                while chunk := src.read(2**20):
                    total += len(chunk)
                    if total > UNPACKED_MAX:
                        raise ValueError("the package is larger than 1.5 GB once unpacked")
                    dst.write(chunk)
            n += 1
    return n


def clean_old_jobs():
    while True:
        cutoff = time.time() - JOB_HOURS * 3600
        for d in JOBS.glob("*"):
            if d.is_dir() and d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)
        time.sleep(3600)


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
        job = q.get("job")
        try:
            if u.path == "/api/result":
                return self._json(result(job))
            if u.path == "/api/decisions":
                return self._json(decisions(job))
            if u.path == "/api/evidence":
                data = place(job)[0]
                c = corpus(data)
                doc = q.get("doc", "")
                if doc not in c.paths or not str(c.paths[doc]).lower().endswith(".pdf"):
                    return self._json({"error": "unknown document"}, 404)
                png = evidence_png(data, doc, int(q.get("page", "0")), q.get("needle", "")[:60])
                return self._send(png, "image/png") if png else self._json({"error": "no page"}, 404)
            if u.path == "/api/excel":
                c = corpus(place(job)[0])
                doc = q.get("doc", "")
                if doc not in ("COST", "CURVE") or doc not in c.paths:
                    return self._json({"error": "unknown workbook"}, 404)
                return self._json(excel_rows(str(c.paths[doc]), q["sheet"], int(q["row"])))
        except NoPackage as ex:
            return self._json({"error": str(ex)}, 404)
        except (KeyError, ValueError) as ex:
            return self._json({"error": str(ex)}, 400)
        return super().do_GET()

    def upload(self):
        n = int(self.headers.get("Content-Length", "0") or 0)
        if not 0 < n <= UPLOAD_MAX:
            return self._json({"error": "send a zip of up to 1 GB"}, 413)
        job = secrets.token_hex(8)
        data, out = JOBS / job / "data", JOBS / job / "output"
        zpath = JOBS / job / "package.zip"
        zpath.parent.mkdir(parents=True)
        try:
            with open(zpath, "wb") as f:
                left = n
                while left:
                    chunk = self.rfile.read(min(left, 2**20))
                    if not chunk:
                        raise ValueError("the upload was cut off")
                    f.write(chunk)
                    left -= len(chunk)
            if not unpack(zpath, data):
                raise ValueError("no PDF, Excel or KMZ files found in the zip")
            zpath.unlink()
            if not Corpus(data).paths:
                raise ValueError("none of the files match a DPR document name (see the list on the upload page)")
            with _review:
                run(data, out, verbose=False)
            r = json.loads((out / "findings.json").read_text(encoding="utf-8"))
            return self._json({"job": job, "findings": len(r["findings"]), "documents": len(r["documents"])})
        except (zipfile.BadZipFile, ValueError) as ex:
            shutil.rmtree(JOBS / job, ignore_errors=True)
            return self._json({"error": str(ex) if not isinstance(ex, zipfile.BadZipFile) else "that file is not a zip"}, 400)
        except Exception as ex:  # a package the rules cannot read must not leave a half-written job behind
            shutil.rmtree(JOBS / job, ignore_errors=True)
            print("review failed:", repr(ex), flush=True)
            return self._json({"error": f"the review could not read this package ({type(ex).__name__})"}, 500)

    def do_POST(self):
        u = urlparse(self.path)
        if u.path == "/api/upload":
            return self.upload()
        job = parse_qs(u.query).get("job", [None])[0]
        n = int(self.headers.get("Content-Length", "0") or 0)
        body = json.loads(self.rfile.read(min(n, 20000)) or b"{}")
        try:
            data, out = place(job)
        except NoPackage as ex:
            return self._json({"error": str(ex)}, 404)
        if u.path == "/api/decisions":
            if body.get("decision") not in OPTIONS or not isinstance(body.get("id"), str):
                return self._json({"error": "bad decision"}, 400)
            with _lock:  # one writer at a time so no decision is lost
                d = decisions(job)
                d[body["id"]] = dict(decision=body["decision"], remarks=str(body.get("remarks", ""))[:2000],
                                     at=time.strftime("%Y-%m-%d %H:%M"))
                out.mkdir(exist_ok=True)
                (out / "officer_decisions.json").write_text(json.dumps(d, indent=1), encoding="utf-8")
            return self._json(d)
        if u.path == "/api/run":
            with _lock, _review:
                run(data, out, verbose=False)
            return self._json(result(job))
        return self._json({"error": "not found"}, 404)


def warm():
    """Read the local documents and every workbook sheet the observations cite, before the first click."""
    try:
        c = corpus(DATA)
        for f in result()["findings"]:
            for e in f["evidence"]:
                m = re.match(r"^(.+?)!(?:row\s*(\d+)|[A-Z]+(\d+))", e.get("locator") or "")
                if m and e["doc"] in ("COST", "CURVE") and e["doc"] in c.paths:
                    sheet_values(str(c.paths[e["doc"]]), m.group(1))
    except Exception as ex:  # warming is only a head start; requests still work without it
        print("warm-up skipped:", ex, flush=True)


def main(port: int = 8600):
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", port))
    JOBS.mkdir(parents=True, exist_ok=True)
    if DATA.is_dir():
        threading.Thread(target=warm, daemon=True).start()
    threading.Thread(target=clean_old_jobs, daemon=True).start()
    srv = ThreadingHTTPServer((host, port), Handler)
    print(f"PathSaakshi on http://{host}:{port}  (Ctrl+C to stop)", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8600)
