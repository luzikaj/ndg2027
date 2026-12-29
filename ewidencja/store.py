"""Baza SQLite i obliczenia. Wszystkie kwoty w groszach (int)."""
from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
import tempfile
from datetime import date, datetime, timedelta

from . import rules

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("Europe/Warsaw")
except Exception:  # noqa: BLE001 – brak danych stref: czas lokalny systemu
    TZ = None

METHODS = ("przelew", "BLIK", "karta", "gotówka", "inne")
BANK_METHODS = ("przelew", "BLIK")   # zapłata przez bank: poz. 42 załącznika do rozporządzenia o kasach
SERVICES = ("Portret numerologiczny", "Horoskop", "Konsultacja tarota")
ADJ_KINDS = ("zwrot", "bonifikata", "skonto")
DOC_KINDS = {"rachunek": "R", "faktura": "F", "ksef": "KSeF"}
CATEGORIES = ("materiały i towary", "reklama", "programy i hosting", "sprzęt", "szkolenia i książki",
              "wysyłka", "prowizje i opłaty", "inne")
SETTINGS = {"seller_name": 200, "seller_address": 300, "seller_nip": 10, "seller_contact": 200,
            "seller_account": 60, "start_date": 10, "unemployed": 1}
MAX_FILE = 10 * 1024 * 1024

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sales(
  id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL, description TEXT NOT NULL,
  client TEXT NOT NULL DEFAULT '', client_type TEXT NOT NULL DEFAULT 'person',
  client_nip TEXT NOT NULL DEFAULT '', client_address TEXT NOT NULL DEFAULT '',
  amount INTEGER NOT NULL, note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL, voided_at TEXT, void_reason TEXT);
CREATE INDEX IF NOT EXISTS sales_date ON sales(date);
CREATE TABLE IF NOT EXISTS adjustments(
  id INTEGER PRIMARY KEY AUTOINCREMENT, sale_id INTEGER NOT NULL REFERENCES sales(id),
  date TEXT NOT NULL, kind TEXT NOT NULL, amount INTEGER NOT NULL, note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS payments(
  id INTEGER PRIMARY KEY AUTOINCREMENT, sale_id INTEGER NOT NULL REFERENCES sales(id),
  date TEXT NOT NULL, amount INTEGER NOT NULL, method TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS costs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL, vendor TEXT NOT NULL, doc_no TEXT NOT NULL DEFAULT '',
  category TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', amount INTEGER NOT NULL,
  foreign_service INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS files(
  id INTEGER PRIMARY KEY AUTOINCREMENT, cost_id INTEGER NOT NULL REFERENCES costs(id) ON DELETE CASCADE,
  name TEXT NOT NULL, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS documents(
  id INTEGER PRIMARY KEY AUTOINCREMENT, sale_id INTEGER NOT NULL REFERENCES sales(id), kind TEXT NOT NULL,
  year INTEGER NOT NULL, seq INTEGER, number TEXT NOT NULL, issued TEXT NOT NULL, snapshot TEXT NOT NULL,
  created_at TEXT NOT NULL, cancelled_at TEXT, UNIQUE(kind, year, seq));
CREATE TABLE IF NOT EXISTS duties(id TEXT PRIMARY KEY, done_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, action TEXT NOT NULL, entity TEXT NOT NULL,
  entity_id INTEGER, before TEXT, after TEXT);
"""


class Invalid(ValueError):
    """Błąd danych od użytkownika – treść trafia do interfejsu."""


def now() -> datetime:
    return datetime.now(TZ) if TZ else datetime.now()


def today() -> str:
    return now().date().isoformat()


def text(obj, key, limit=300, required=None) -> str:
    v = str(obj.get(key) or "").strip()[:limit]
    if required and not v:
        raise Invalid(required)
    return v


def cents(v) -> int:
    """'1 234,50' -> 123450. Tylko kwoty dodatnie."""
    s = str(v if v is not None else "").replace("\u00a0", "").replace(" ", "").replace("zł", "").replace(",", ".")
    whole, _, frac = s.partition(".")
    if not whole.isdecimal() or not whole.isascii() or len(whole) > 9 or len(frac) > 2 \
            or (frac and not (frac.isdecimal() and frac.isascii())):
        raise Invalid("Podaj kwotę, np. 250 albo 250,50.")
    c = int(whole) * 100 + int(frac.ljust(2, "0") or 0)
    if c <= 0:
        raise Invalid("Kwota musi być większa od zera.")
    return c


def day(v, label="datę", future=False) -> str:
    try:
        d = date.fromisoformat(str(v or "")).isoformat()
    except ValueError:
        raise Invalid(f"Podaj {label}.") from None
    if not future and d > today():
        raise Invalid("Data nie może być z przyszłości.")
    if d < "2018-04-30":
        raise Invalid("Działalność nierejestrowana istnieje od 30.04.2018 – sprawdź datę.")
    return d


def nip(v) -> str:
    s = "".join(ch for ch in str(v or "") if ch in "0123456789")
    if not s:
        return ""
    if len(s) != 10 or sum(int(a) * b for a, b in zip(s, (6, 5, 7, 2, 3, 4, 5, 6, 7))) % 11 != int(s[9]):
        raise Invalid("NIP jest nieprawidłowy – sprawdź cyfry.")
    return s


def money(c: int | None) -> str:
    c = c or 0
    return f"{'-' if c < 0 else ''}{abs(c) // 100},{abs(c) % 100:02d}"


def zl(c: int) -> str:
    """Kwota do czytania, z odstępem tysięcy (w CSV zostaje bez odstępów)."""
    whole, _, frac = money(c).partition(",")
    return f"{int(whole):,}".replace(",", "\u00a0") + "," + frac


def cell(v) -> str:
    """Tekst w CSV nie może zostać potraktowany przez arkusz jako formuła."""
    s = str(v or "")
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def csv_bytes(header, rows) -> bytes:
    buf = io.StringIO(newline="")
    w = csv.writer(buf, delimiter=";")
    w.writerow(header)
    w.writerows(rows)
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


class Store:
    def __init__(self, path: str):
        self.path = path
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(SCHEMA)
        if "goods" not in {r["name"] for r in self.db.execute("PRAGMA table_info(sales)")}:
            self.db.execute("ALTER TABLE sales ADD COLUMN goods INTEGER NOT NULL DEFAULT 0")   # bazy z 0.1.0
            self.db.commit()

    def close(self):
        self.db.close()

    # ------------------------------------------------------------ pomocnicze
    def all(self, sql, *a):
        return [dict(r) for r in self.db.execute(sql, a)]

    def one(self, table, id_):
        r = self.db.execute(f"SELECT * FROM {table} WHERE id=?", (id_,)).fetchone()
        if not r:
            raise Invalid("Nie ma takiego wpisu – odśwież stronę.")
        return dict(r)

    def log(self, action, entity, id_, before=None, after=None):
        j = lambda x: json.dumps(x, ensure_ascii=False) if x is not None else None
        self.db.execute("INSERT INTO audit(ts,action,entity,entity_id,before,after) VALUES(?,?,?,?,?,?)",
                        (now().isoformat(timespec="seconds"), action, entity, id_, j(before), j(after)))

    def insert(self, table, row):
        row = {**row, "created_at": now().isoformat(timespec="seconds")}
        cur = self.db.execute(f"INSERT INTO {table}({','.join(row)}) VALUES({','.join('?' * len(row))})",
                              tuple(row.values()))
        self.log("dodano", table, cur.lastrowid, after=row)
        return cur.lastrowid

    def update(self, table, id_, row):
        before = self.one(table, id_)
        changed = {k: v for k, v in row.items() if before[k] != v}
        if changed:
            self.db.execute(f"UPDATE {table} SET {','.join(k + '=?' for k in changed)} WHERE id=?",
                            (*changed.values(), id_))
            self.log("zmieniono", table, id_, {k: before[k] for k in changed}, changed)

    # ------------------------------------------------------------ ustawienia
    def settings(self) -> dict:
        s = {k: "" for k in SETTINGS}
        wages = {str(y): w for y, w in rules.MIN_WAGE.items()}
        for r in self.db.execute("SELECT key,value FROM settings"):
            if r["key"].startswith("wage:"):
                wages[r["key"][5:]] = int(r["value"])
            elif r["key"] in s:
                s[r["key"]] = r["value"]
        return {**s, "wages": wages}

    def save_settings(self, obj):
        new = {k: text(obj, k, n) for k, n in SETTINGS.items() if k in obj}
        if "seller_nip" in new:
            new["seller_nip"] = nip(obj["seller_nip"])
        if new.get("start_date"):
            new["start_date"] = day(new["start_date"], "datę rozpoczęcia", future=True)
        if "unemployed" in new:
            new["unemployed"] = "1" if obj["unemployed"] in (True, "1") else ""
        for y, v in (obj.get("wages") or {}).items():
            if not (str(y).isdecimal() and 2026 <= int(y) <= 2100):
                raise Invalid("Zły rok płacy minimalnej.")
            if str(v).strip():
                new[f"wage:{int(y)}"] = str(cents(v))
        for k, v in new.items():
            self.db.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                            (k, v))
        self.log("zmieniono", "settings", None, after=new)

    def limit(self, year: int) -> int | None:
        if year < rules.FIRST_QUARTERLY_YEAR:
            return None
        w = self.settings()["wages"].get(str(year))
        return rules.quarter_limit(w) if w else None

    # ------------------------------------------------------------ sprzedaż
    def sale_row(self, obj):
        kind = "firm" if obj.get("client_type") == "firm" else "person"
        return {"date": day(obj.get("date"), "datę sprzedaży"),
                "description": text(obj, "description", 300, "Wpisz, co zostało sprzedane."),
                "client": text(obj, "client", 200), "client_type": kind,
                "client_nip": nip(obj.get("client_nip")) if kind == "firm" else "",
                "client_address": text(obj, "client_address"), "amount": cents(obj.get("amount")),
                "goods": 1 if obj.get("goods") else 0, "note": text(obj, "note", 1000)}

    def add_sale(self, obj) -> int:
        row = self.sale_row(obj)
        pay = None
        if obj.get("paid"):
            pay = {"date": day(obj.get("paid_date") or row["date"], "datę zapłaty"), "amount": row["amount"],
                   "method": self.method(obj)}
        id_ = self.insert("sales", row)
        if pay:
            self.insert("payments", {"sale_id": id_, **pay})
        if obj.get("document"):
            self.issue(id_, {"kind": obj["document"], "seller_name": obj.get("seller_name")})
        return id_

    def active_sale(self, id_):
        s = self.one("sales", id_)
        if s["voided_at"]:
            raise Invalid("Ten wpis jest unieważniony.")
        return s

    def active_docs(self, id_):
        return self.all("SELECT * FROM documents WHERE sale_id=? AND cancelled_at IS NULL", id_)

    def sums(self, id_):
        adj = self.db.execute("SELECT COALESCE(SUM(amount),0) FROM adjustments WHERE sale_id=?", (id_,)).fetchone()[0]
        paid = self.db.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE sale_id=?", (id_,)).fetchone()[0]
        return adj, paid

    def edit_sale(self, id_, obj):
        old, row = self.active_sale(id_), self.sale_row(obj)
        keys = ("date", "description", "client", "client_type", "client_nip", "client_address", "amount")
        if self.active_docs(id_) and any(old[k] != row[k] for k in keys):
            raise Invalid("Do tej sprzedaży wystawiono dokument. Najpierw go anuluj, potem popraw wpis.")
        if self.sums(id_)[0] > row["amount"]:
            raise Invalid("Kwota nie może być niższa niż zwroty i bonifikaty do tej sprzedaży.")
        first = self.db.execute("SELECT MIN(date) FROM adjustments WHERE sale_id=?", (id_,)).fetchone()[0]
        if first and first < row["date"]:
            raise Invalid("Data sprzedaży nie może być późniejsza niż data zwrotu lub bonifikaty.")
        self.update("sales", id_, row)

    def void_sale(self, id_, obj):
        self.active_sale(id_)
        reason = text(obj, "reason", 300, "Podaj powód unieważnienia.")
        if self.active_docs(id_):
            raise Invalid("Najpierw anuluj dokument wystawiony do tej sprzedaży.")
        if self.db.execute("SELECT 1 FROM payments WHERE sale_id=?", (id_,)).fetchone():
            raise Invalid("Ta sprzedaż ma wpłaty. Jeśli klient dostał pieniądze z powrotem, dodaj zwrot. "
                          "Jeśli wpis jest pomyłką, najpierw usuń wpłaty.")
        self.update("sales", id_, {"voided_at": now().isoformat(timespec="seconds"), "void_reason": reason})

    @staticmethod
    def method(obj):
        m = obj.get("method") or "przelew"
        if m not in METHODS:
            raise Invalid("Nieznana metoda płatności.")
        return m

    def add_payment(self, id_, obj):
        s = self.active_sale(id_)
        amount, (adj, paid) = cents(obj.get("amount")), self.sums(id_)
        if paid + amount > s["amount"] - adj:
            raise Invalid("Wpłaty przekroczyłyby kwotę sprzedaży. Napiwek lub dopłatę dodaj jako osobną sprzedaż.")
        self.insert("payments", {"sale_id": id_, "date": day(obj.get("date"), "datę zapłaty"),
                                 "amount": amount, "method": self.method(obj)})

    def delete_payment(self, id_):
        p = self.one("payments", id_)
        if p["amount"] < 0:
            raise Invalid("Zwrotu pieniędzy nie usuwa się osobno od korekty.")
        if self.sums(p["sale_id"])[1] - p["amount"] < 0:
            raise Invalid("Do tej wpłaty zapisano już zwrot pieniędzy.")
        self.db.execute("DELETE FROM payments WHERE id=?", (id_,))
        self.log("usunięto", "payments", id_, before=p)

    def add_adjustment(self, id_, obj):
        s, (adj, paid) = self.active_sale(id_), self.sums(id_)
        amount, d, kind = cents(obj.get("amount")), day(obj.get("date"), "datę korekty"), obj.get("kind")
        if kind not in ADJ_KINDS:
            raise Invalid("Wybierz rodzaj korekty.")
        if d < s["date"]:
            raise Invalid("Korekta nie może być wcześniejsza niż sprzedaż.")
        if adj + amount > s["amount"]:
            raise Invalid("Korekty nie mogą przekroczyć kwoty sprzedaży.")
        over = paid - (s["amount"] - adj - amount)   # tyle klient zapłacił ponad nową należność
        self.insert("adjustments", {"sale_id": id_, "date": d, "kind": kind, "amount": amount,
                                    "note": text(obj, "note")})
        if over > 0:
            self.insert("payments", {"sale_id": id_, "date": d, "amount": -over, "method": self.method(obj)})

    def sale(self, id_) -> dict:
        s = self.one("sales", id_)
        adj, paid = self.sums(id_)
        docs = self.all("SELECT id,kind,number,issued,cancelled_at FROM documents WHERE sale_id=? ORDER BY id", id_)
        hist = self.all("""SELECT ts,action,entity,before,after FROM audit WHERE (entity='sales' AND entity_id=?1)
            OR (entity IN ('payments','adjustments','documents')
                AND json_extract(COALESCE(after,before),'$.sale_id')=?1) ORDER BY id""", id_)
        return {**s, "adjusted": adj, "paid": paid, "due": s["amount"] - adj - paid, "documents": docs,
                "payments": self.all("SELECT * FROM payments WHERE sale_id=? ORDER BY date,id", id_),
                "adjustments": self.all("SELECT * FROM adjustments WHERE sale_id=? ORDER BY date,id", id_),
                "history": [{"ts": h["ts"], "action": h["action"], "entity": h["entity"]} for h in hist]}

    def ledger(self, year: int) -> list[dict]:
        """Ewidencja sprzedaży roku: sprzedaż i korekty chronologicznie, z sumą narastającą kwartału i roku."""
        y = str(year)
        paid = {r["sale_id"]: r["s"] for r in self.db.execute(
            "SELECT sale_id,SUM(amount) s FROM payments GROUP BY sale_id")}
        adj = {r["sale_id"]: r["s"] for r in self.db.execute(
            "SELECT sale_id,SUM(amount) s FROM adjustments GROUP BY sale_id")}
        docs = {}
        for r in self.db.execute("SELECT sale_id,number FROM documents WHERE cancelled_at IS NULL ORDER BY id"):
            docs.setdefault(r["sale_id"], []).append(r["number"])
        rows = []
        for s in self.all("SELECT * FROM sales WHERE substr(date,1,4)=?", y):
            late = (date.fromisoformat(s["created_at"][:10]) - date.fromisoformat(s["date"])).days > 1
            rows.append({**s, "type": "sale", "sale_id": s["id"], "counts": not s["voided_at"], "late": late,
                         "due": 0 if s["voided_at"] else s["amount"] - adj.get(s["id"], 0) - paid.get(s["id"], 0),
                         "docs": ", ".join(docs.get(s["id"], []))})
        for a in self.all("""SELECT a.*, s.date sale_date, s.description, s.client, s.client_type, s.goods FROM adjustments a
                             JOIN sales s ON s.id=a.sale_id WHERE substr(a.date,1,4)=? AND s.voided_at IS NULL""", y):
            same = a["sale_date"][:4] == y and rules.quarter_of(a["sale_date"]) == rules.quarter_of(a["date"])
            rows.append({**a, "type": "adj", "amount": -a["amount"], "counts": True, "in_limit": same, "due": 0,
                         "docs": "", "late": False})
        rows.sort(key=lambda r: (r["date"], r["type"] == "adj", r["id"]))
        lp = total = 0
        q_run = {1: 0, 2: 0, 3: 0, 4: 0}
        for r in rows:
            q = r["quarter"] = rules.quarter_of(r["date"])
            if r["counts"]:
                lp += 1
                total += r["amount"]
                if r.get("in_limit", True):
                    q_run[q] += r["amount"]
            r["lp"], r["run_q"], r["run_y"] = (lp if r["counts"] else None), q_run[q], total
        return rows

    def quarters(self, year: int, rows=None) -> list[dict]:
        rows = self.ledger(year) if rows is None else rows
        limit, out = self.limit(year), []
        for q in (1, 2, 3, 4):
            mine = [r for r in rows if r["quarter"] == q and r["counts"]]
            used = mine[-1]["run_q"] if mine else 0
            crossed = next((r["date"] for r in mine if limit and r["run_q"] > limit), None)
            out.append({"quarter": q, "limit": limit, "used": used, "left": limit - used if limit else None,
                        "crossed": crossed, "ceidg_until": rules.ceidg_deadline(crossed) if crossed else None})
        return out

    def cash_register(self, year: int, rows=None) -> dict:
        rows = self.ledger(year) if rows is None else rows
        limit = rules.cash_register_limit(year, self.settings()["start_date"])
        total, crossed = 0, None
        for r in rows:
            if r["counts"] and r["client_type"] == "person":
                total += r["amount"]
                if total > limit and not crossed:
                    crossed = r["date"]
        # sprzedaż osobom prywatnym bez zwolnienia „zapłata przez bank”: towary i usługi z zapłatą inną niż bankowa
        marks = ",".join("?" * len(BANK_METHODS))
        other = sum(r["amount"] for r in rows if r["counts"] and r["client_type"] == "person" and r["goods"])
        other += sum(r["amount"] for r in rows if r["type"] == "sale" and r["counts"] and not r["goods"]
                     and r["client_type"] == "person" and self.db.execute(
                         f"SELECT 1 FROM payments WHERE sale_id=? AND amount>0 AND method NOT IN ({marks})",
                         (r["id"], *BANK_METHODS)).fetchone())
        return {"limit": limit, "used": total, "other": other, "crossed": crossed,
                "required_from": rules.cash_register_from(crossed) if crossed else None}

    # ------------------------------------------------------------ koszty
    def cost_row(self, obj):
        cat = obj.get("category")
        if cat not in CATEGORIES:
            raise Invalid("Wybierz kategorię kosztu.")
        return {"date": day(obj.get("date"), "datę zapłaty"), "vendor": text(obj, "vendor", 200, "Wpisz sprzedawcę."),
                "doc_no": text(obj, "doc_no", 100), "category": cat, "description": text(obj, "description"),
                "amount": cents(obj.get("amount")), "foreign_service": 1 if obj.get("foreign_service") else 0}

    def add_cost(self, obj):
        return self.insert("costs", self.cost_row(obj))

    def edit_cost(self, id_, obj):
        self.update("costs", id_, self.cost_row(obj))

    def delete_cost(self, id_):
        c = self.one("costs", id_)
        self.db.execute("DELETE FROM costs WHERE id=?", (id_,))
        self.log("usunięto", "costs", id_, before=c)

    def costs(self, year):
        rows = self.all("SELECT * FROM costs WHERE substr(date,1,4)=? ORDER BY date,id", str(year))
        files = {}
        for f in self.all("SELECT id,cost_id,name FROM files ORDER BY id"):
            files.setdefault(f["cost_id"], []).append({"id": f["id"], "name": f["name"]})
        return [{**r, "files": files.get(r["id"], [])} for r in rows]

    def add_file(self, cost_id, name, data):
        self.one("costs", cost_id)
        if not data or len(data) > MAX_FILE:
            raise Invalid("Plik jest pusty albo większy niż 10 MB.")
        name = os.path.basename(name.replace("\\", "/"))[:150] or "plik"
        cur = self.db.execute("INSERT INTO files(cost_id,name,data) VALUES(?,?,?)", (cost_id, name, data))
        self.log("dodano", "files", cur.lastrowid, after={"cost_id": cost_id, "name": name})
        return cur.lastrowid

    def delete_file(self, id_):
        f = self.one("files", id_)
        self.db.execute("DELETE FROM files WHERE id=?", (id_,))
        self.log("usunięto", "files", id_, before={"cost_id": f["cost_id"], "name": f["name"]})

    # ------------------------------------------------------------ dokumenty
    def issue(self, sale_id, obj):
        s, kind = self.sale(sale_id), obj.get("kind")
        if s["voided_at"]:
            raise Invalid("Ten wpis jest unieważniony.")
        if kind not in DOC_KINDS:
            raise Invalid("Wybierz rodzaj dokumentu.")
        if self.active_docs(sale_id):
            raise Invalid("Do tej sprzedaży jest już dokument. Anuluj go, żeby wystawić nowy.")
        buyer = {k: text(obj, k, 200 if k == "client" else 300) for k in ("client", "client_address") if k in obj}
        if buyer:                                    # dane nabywcy uzupełnione przy wystawianiu
            self.update("sales", sale_id, buyer)
            s.update(buyer)
        issued = day(obj.get("issued") or today(), "datę wystawienia")
        if issued < s["date"]:
            raise Invalid("Dokument nie może być wcześniejszy niż sprzedaż.")
        if kind == "ksef":
            if s["client_type"] != "firm":
                raise Invalid("Numer KSeF zapisuje się przy sprzedaży dla firmy.")
            number = text(obj, "number", 60, "Wpisz numer nadany przez KSeF.")
            seq = None
        else:
            if s["client_type"] == "firm" and issued >= rules.KSEF_ALL_FROM:
                raise Invalid("Od 1.01.2027 fakturę dla firmy wystawia się w KSeF. Wystaw ją tam i zapisz tutaj "
                              "nadany numer.")
            if not s["client"]:
                raise Invalid("Uzupełnij nazwę klienta – musi być na dokumencie.")
            seq = 1 + self.db.execute("SELECT COALESCE(MAX(seq),0) FROM documents WHERE kind=? AND year=?",
                                      (kind, int(issued[:4]))).fetchone()[0]
            number = f"{DOC_KINDS[kind]}/{seq}/{issued[:4]}"
        if not self.settings()["seller_name"] and text(obj, "seller_name"):
            self.save_settings({"seller_name": obj["seller_name"]})
        st = self.settings()
        if kind != "ksef" and not st["seller_name"]:
            raise Invalid("Wpisz swoje imię i nazwisko – musi być na dokumencie.")
        snap = {"seller": {k: st[k] for k in ("seller_name", "seller_address", "seller_nip", "seller_contact",
                                              "seller_account")},
                "sale": {k: s[k] for k in ("date", "description", "client", "client_type", "client_nip",
                                           "client_address")},
                "amount": s["amount"] - s["adjusted"], "paid": s["paid"]}
        return self.insert("documents", {"sale_id": sale_id, "kind": kind, "year": int(issued[:4]), "seq": seq,
                                         "number": number, "issued": issued,
                                         "snapshot": json.dumps(snap, ensure_ascii=False)})

    def cancel_document(self, id_):
        if self.one("documents", id_)["cancelled_at"]:
            raise Invalid("Dokument jest już anulowany.")
        self.update("documents", id_, {"cancelled_at": now().isoformat(timespec="seconds")})

    def documents(self, year):
        rows = self.all("SELECT * FROM documents WHERE year=? ORDER BY issued,id", year)
        for r in rows:
            snap = json.loads(r.pop("snapshot"))
            r.update(client=snap["sale"]["client"], description=snap["sale"]["description"], amount=snap["amount"])
        return rows

    # ------------------------------------------------------------ rok i PIT
    def year(self, year: int, other_income: int = 0) -> dict:
        y = str(year)
        months = [{"month": f"{y}-{m:02d}", "due": 0, "received": 0, "costs": 0} for m in range(1, 13)]
        rows = self.ledger(year)
        for r in rows:
            if r["counts"]:
                months[int(r["date"][5:7]) - 1]["due"] += r["amount"]
        for table, key in (("payments", "received"), ("costs", "costs")):
            for r in self.db.execute(f"SELECT substr(date,6,2) m, SUM(amount) s FROM {table} "
                                     "WHERE substr(date,1,4)=? GROUP BY m", (y,)):
                months[int(r["m"]) - 1][key] = r["s"]
        rev, cost = sum(m["received"] for m in months), sum(m["costs"] for m in months)
        income = rev - cost
        return {"year": year, "months": months, "revenue": rev, "costs": cost, "income": income,
                "due": sum(m["due"] for m in months), "quarters": self.quarters(year, rows),
                "register": self.cash_register(year, rows), "other_income": other_income,
                "tax": rules.tax(other_income + max(0, income)) - rules.tax(other_income),
                "pit_deadline": f"{year + 1}-04-30", "keep_until": f"{year + 6}-12-31"}

    def years(self):
        ys = {int(today()[:4])}
        for t in ("sales", "costs", "payments", "adjustments"):
            ys |= {int(r[0]) for r in self.db.execute(f"SELECT DISTINCT substr(date,1,4) FROM {t}")}
        return sorted(ys, reverse=True)

    # ------------------------------------------------------------ ostrzeżenia
    def alerts(self) -> list[dict]:
        out, t = [], today()
        y, q = int(t[:4]), rules.quarter_of(t)
        add = lambda level, title, body: out.append({"level": level, "title": title, "text": body})
        st = self.settings()
        rows = self.ledger(y)
        qs = self.quarters(y, rows)
        if y >= rules.FIRST_QUARTERLY_YEAR and not self.limit(y):
            add("warn", f"Brak płacy minimalnej na {y} r.", "Wpisz ją w Ustawieniach, żeby policzyć limit kwartalny.")
        for prev in (y - 1, y):
            for x in (qs if prev == y else self.quarters(prev)):
                if x["crossed"]:
                    add("bad", f"Limit {x['quarter']}. kwartału {prev} przekroczony {pl(x['crossed'])}",
                        f"Od tego dnia to działalność gospodarcza. Termin wniosku do CEIDG: {pl(x['ceidg_until'])}.")
        cur = qs[q - 1]
        if cur["limit"] and not cur["crossed"] and cur["used"] >= cur["limit"] * 0.8:
            add("warn", "Zbliża się limit kwartalny",
                f"Do końca kwartału możesz jeszcze sprzedać za {zl(cur['left'])} zł.")
        for prev in (y - 1, y):
            k = self.cash_register(prev, rows if prev == y else None)
            if k["crossed"]:
                if k["other"]:
                    add("bad", f"Próg kasy fiskalnej przekroczony {pl(k['crossed'])}",
                        f"Kasa jest potrzebna od {pl(k['required_from'])} przy towarach i usługach opłaconych inaczej niż "
                        f"przelewem lub BLIK-iem. Takiej sprzedaży było {zl(k['other'])} zł.")
                else:
                    add("warn", f"Próg kasy fiskalnej przekroczony {pl(k['crossed'])}",
                        f"Usługi opłacone w całości przelewem lub BLIK-iem są nadal zwolnione. Od {pl(k['required_from'])} "
                        "nie przyjmuj gotówki bez kasy.")
            elif prev == y and k["used"] >= k["limit"] * 0.8:
                add("warn", "Zbliża się próg kasy fiskalnej",
                    f"Sprzedaż osobom prywatnym: {zl(k['used'])} z {zl(k['limit'])} zł.")
        first = date.fromisoformat(t).replace(day=1)
        for m in ((first - timedelta(days=1)).isoformat()[:7], t[:7]):
            s = self.db.execute("SELECT SUM(amount) FROM costs WHERE foreign_service=1 AND substr(date,1,7)=?",
                                (m,)).fetchone()[0]
            nxt = (date.fromisoformat(m + "-28") + timedelta(days=4)).replace(day=25).isoformat()
            if s and t <= nxt:
                add("warn", f"Import usług za {m[5:]}.{m[:4]}: {zl(s)} zł",
                    f"VAT-9M i zapłata VAT do {pl(nxt)}. Wcześniej potrzebna jest rejestracja do VAT-UE.")
        if st["unemployed"] and st["wages"].get(str(y)):
            m = sum(r["amount"] for r in rows if r["counts"] and r["date"][:7] == t[:7])
            half = st["wages"][str(y)] // 2
            if m > half * 0.8:
                add("bad" if m > half else "warn", "Status bezrobotnego: limit miesięczny",
                    f"Przychód w tym miesiącu: {zl(m)} z {zl(half)} zł.")
        if t[5:] <= "04-30":
            p = self.year(y - 1)
            if p["revenue"] or p["costs"]:
                add("warn", f"PIT-36 za {y - 1} r.", f"Złóż zeznanie i zapłać podatek do 30.04.{y}.")
        return out

    def duties(self):
        done = {r["id"]: r["done_at"] for r in self.db.execute("SELECT * FROM duties")}
        return [{"group": g, "items": [{"id": i, "title": t, "text": x, "url": u, "who": w, "done_at": done.get(i)}
                                       for i, t, x, u, w in items]} for g, items in rules.DUTIES]

    def set_duty(self, id_, done):
        if id_ not in rules.DUTY_IDS:
            raise Invalid("Nieznany obowiązek.")
        self.db.execute("DELETE FROM duties WHERE id=?", (id_,))
        if done:
            self.db.execute("INSERT INTO duties VALUES(?,?)", (id_, today()))

    # ------------------------------------------------------------ eksport i kopia
    def export(self, what, year) -> bytes:
        if what == "ewidencja":
            return csv_bytes(
                ["Lp.", "Data", "Opis", "Klient", "Rodzaj", "Kwota", "Narastająco w kwartale", "Narastająco w roku",
                 "Dokument", "Do zapłaty", "Uwagi"],
                [[r["lp"] or "", r["date"], cell(r["description"]), cell(r["client"]),
                  "unieważniona" if not r["counts"] else "sprzedaż" if r["type"] == "sale" else r["kind"],
                  money(r["amount"]), money(r["run_q"]), money(r["run_y"]), cell(r["docs"]), money(r["due"]),
                  cell(r.get("void_reason") or r["note"])] for r in self.ledger(year)])
        if what == "koszty":
            return csv_bytes(
                ["Data zapłaty", "Sprzedawca", "Nr dowodu", "Kategoria", "Opis", "Kwota", "Import usług", "Załączniki"],
                [[r["date"], cell(r["vendor"]), cell(r["doc_no"]), r["category"], cell(r["description"]),
                  money(r["amount"]), "tak" if r["foreign_service"] else "", cell(", ".join(f["name"] for f in r["files"]))]
                 for r in self.costs(year)])
        if what == "wplaty":
            return csv_bytes(["Data", "Klient", "Opis", "Metoda", "Kwota"],
                             [[r["date"], cell(r["client"]), cell(r["description"]), r["method"], money(r["amount"])]
                              for r in self.all("""SELECT p.*, s.client, s.description FROM payments p
                                  JOIN sales s ON s.id=p.sale_id WHERE substr(p.date,1,4)=? ORDER BY p.date,p.id""",
                                                str(year))])
        raise Invalid("Nieznany eksport.")

    def backup(self) -> bytes:
        fd, tmp = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            dst = sqlite3.connect(tmp)
            with dst:
                self.db.backup(dst)
            dst.close()
            with open(tmp, "rb") as f:
                return f.read()
        finally:
            os.unlink(tmp)


def pl(iso: str) -> str:
    return f"{iso[8:10]}.{iso[5:7]}.{iso[:4]}"
