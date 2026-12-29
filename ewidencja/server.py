"""Serwer HTTP bez zewnętrznych zależności (tylko biblioteka standardowa)."""
from __future__ import annotations

import base64
import hmac
import json
import mimetypes
import os
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

from . import __version__, printing, rules, store
from .store import Invalid, Store

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
STATIC = {"/": "index.html", "/app.css": "app.css", "/app.js": "app.js", "/favicon.svg": "favicon.svg"}
MAX_BODY = store.MAX_FILE + 1024
INLINE = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def make_handler(st: Store, username="", password=""):
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        server_version = "Ewidencja"
        protocol_version = "HTTP/1.1"
        timeout = 60

        def log_message(self, fmt, *args):
            sys.stderr.write(f"{self.address_string()} {fmt % args}\n")

        def send(self, data: bytes, ctype, status=200, extra=None):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def json(self, obj, status=200):
            self.send(json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8", status)

        def fail(self, status, msg):
            self.json({"error": msg}, status)

        def attach(self, data, name, ctype="application/octet-stream", disp="attachment"):
            self.send(data, ctype, extra={"Content-Disposition": f"{disp}; filename*=UTF-8''{quote(name)}"})

        def authorized(self):
            if not password:
                return True
            h = self.headers.get("Authorization", "")
            if h.startswith("Basic "):
                try:
                    u, _, p = base64.b64decode(h[6:]).partition(b":")
                except ValueError:
                    u = p = b""
                if hmac.compare_digest(u, username.encode()) & hmac.compare_digest(p, password.encode()):
                    return True
            return False

        def handle_request(self, method):
            url = urlparse(self.path)
            qs = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if length < 0 or length > MAX_BODY or self.headers.get("Transfer-Encoding"):
                self.close_connection = True
                return self.fail(413, "Za duże dane (limit 10 MB).")
            if url.path == "/healthz":
                return self.json({"ok": True})
            if not self.authorized():
                self.close_connection = True
                return self.send(b"Wymagane logowanie", "text/plain; charset=utf-8", 401,
                                 {"WWW-Authenticate": 'Basic realm="Ewidencja", charset="UTF-8"'})
            body = self.rfile.read(length) if length else b""
            # obca strona nie wyśle tego nagłówka bez CORS, więc nie wykona zmian w imieniu zalogowanej osoby
            if method != "GET" and self.headers.get("X-Requested-With") != "ewidencja":
                return self.fail(403, "Żądanie odrzucone.")
            try:
                with lock:
                    try:
                        self.dispatch(method, url.path, qs, body)
                        st.db.commit()
                    except BaseException:
                        st.db.rollback()
                        raise
            except Invalid as ex:
                self.fail(400, str(ex))
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True
            except Exception as ex:  # noqa: BLE001
                self.log_message("error: %r", ex)
                self.fail(500, "Błąd serwera – szczegóły są w logu.")

        do_GET = lambda self: self.handle_request("GET")
        do_POST = lambda self: self.handle_request("POST")
        do_PUT = lambda self: self.handle_request("PUT")
        do_DELETE = lambda self: self.handle_request("DELETE")

        def dispatch(self, method, path, qs, body):
            if method == "GET" and path in STATIC:
                fp = os.path.join(STATIC_DIR, STATIC[path])
                with open(fp, "rb") as f:
                    return self.send(f.read(), (mimetypes.guess_type(fp)[0] or "text/plain") + "; charset=utf-8")
            year = qs.get("year", store.today()[:4])
            if not re.fullmatch(r"20\d\d", year):
                raise Invalid("Zły rok.")
            year = int(year)

            if method == "GET":
                if path == "/api/state":
                    return self.json({"today": store.today(), "version": __version__, "years": st.years(),
                                      "settings": st.settings(), "alerts": st.alerts(),
                                      "methods": store.METHODS, "categories": store.CATEGORIES,
                                      "adj_kinds": store.ADJ_KINDS, "services": store.SERVICES, "ksef_from": rules.KSEF_ALL_FROM})
                if path == "/api/ledger":
                    rows = st.ledger(year)
                    return self.json({"rows": rows, "quarters": st.quarters(year, rows),
                                      "register": st.cash_register(year, rows)})
                if path == "/api/costs":
                    return self.json(st.costs(year))
                if path == "/api/documents":
                    return self.json(st.documents(year))
                if path == "/api/year":
                    other = qs.get("other", "").strip()
                    return self.json(st.year(year, store.cents(other) if other.strip("0,. ") else 0))
                if path == "/api/duties":
                    return self.json(st.duties())
                if path == "/api/backup":
                    return self.attach(st.backup(), f"ewidencja-{store.today()}.db")
                if m := re.fullmatch(r"/api/export/(ewidencja|koszty|wplaty)\.csv", path):
                    return self.attach(st.export(m[1], year), f"{m[1]}-{year}.csv", "text/csv; charset=utf-8")
                if path == "/druk/ewidencja":
                    return self.send(printing.ledger(year, st.ledger(year), st.settings()["seller_name"]),
                                     "text/html; charset=utf-8")
                if m := re.fullmatch(r"/druk/dokument/(\d{1,12})", path):
                    doc = st.one("documents", int(m[1]))
                    if doc["kind"] == "ksef":
                        raise Invalid("Fakturę z KSeF pobierz z KSeF.")
                    return self.send(printing.document(doc), "text/html; charset=utf-8")
                if m := re.fullmatch(r"/api/sales/(\d{1,12})", path):
                    return self.json(st.sale(int(m[1])))
                if m := re.fullmatch(r"/api/files/(\d{1,12})", path):
                    f = st.one("files", int(m[1]))
                    ctype = INLINE.get(os.path.splitext(f["name"])[1].lower())
                    return self.attach(f["data"], f["name"], ctype or "application/octet-stream",
                                       "inline" if ctype else "attachment")
                return self.fail(404, "Nie znaleziono")

            if method == "POST" and (m := re.fullmatch(r"/api/costs/(\d{1,12})/files", path)):
                return self.json({"id": st.add_file(int(m[1]), qs.get("name", ""), body)})
            try:
                obj = json.loads(body or b"{}")
            except ValueError:
                obj = None
            if not isinstance(obj, dict):
                raise Invalid("Złe dane.")
            m = re.fullmatch(r"/api/(\w+)(?:/([\w-]{1,30}))?(?:/(\w+))?", path)
            if not m:
                return self.fail(404, "Nie znaleziono")
            key = (method, m[1], m[3])
            raw = m[2]
            if key == ("PUT", "settings", None):
                st.save_settings(obj)
            elif key == ("PUT", "duties", None) and raw:
                st.set_duty(raw, bool(obj.get("done")))
            elif key == ("POST", "sales", None) and not raw:
                return self.json({"id": st.add_sale(obj)})
            elif key == ("POST", "costs", None) and not raw:
                return self.json({"id": st.add_cost(obj)})
            elif raw and raw.isdecimal() and len(raw) < 13:
                id_ = int(raw)
                action = {
                    ("PUT", "sales", None): lambda: st.edit_sale(id_, obj),
                    ("POST", "sales", "void"): lambda: st.void_sale(id_, obj),
                    ("POST", "sales", "payments"): lambda: st.add_payment(id_, obj),
                    ("POST", "sales", "adjustments"): lambda: st.add_adjustment(id_, obj),
                    ("POST", "sales", "documents"): lambda: st.issue(id_, obj),
                    ("POST", "documents", "cancel"): lambda: st.cancel_document(id_),
                    ("DELETE", "payments", None): lambda: st.delete_payment(id_),
                    ("PUT", "costs", None): lambda: st.edit_cost(id_, obj),
                    ("DELETE", "costs", None): lambda: st.delete_cost(id_),
                    ("DELETE", "files", None): lambda: st.delete_file(id_),
                }.get(key)
                if not action:
                    return self.fail(404, "Nie znaleziono")
                return self.json({"ok": True, "id": action()})
            else:
                return self.fail(404, "Nie znaleziono")
            return self.json({"ok": True})

    return Handler


def serve(host, port, db_path, username="", password=""):
    st = Store(db_path)
    httpd = ThreadingHTTPServer((host, port), make_handler(st, username, password))
    print(f"Ewidencja {__version__}: http://{host}:{port}  (baza: {db_path}, "
          f"{'z logowaniem' if password else 'BEZ logowania'})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        st.close()
