"""Dokumenty i ewidencja do druku (przeglądarka: Drukuj → Zapisz jako PDF)."""
from __future__ import annotations

import json
from html import escape as e

from .store import pl, zl as money

CSS = """
:root{color-scheme:light}*{box-sizing:border-box}
body{margin:0;background:#FAFBF9;color:#18233A;font:14px/1.5 ui-sans-serif,system-ui,"Segoe UI","Noto Sans",Cantarell,sans-serif}
.page{width:210mm;max-width:100%;min-height:270mm;margin:24px auto;padding:20mm 18mm;background:#fff;border:1px solid #E2E6E3}
.top{display:flex;justify-content:space-between;gap:24px;align-items:flex-start;padding-bottom:18px;border-bottom:1px solid #CBD2CE}
h1{margin:0;font-size:26px;letter-spacing:-.02em}.muted{color:#5A6478}
.dates{text-align:right;font-variant-numeric:tabular-nums}
.sides{display:grid;grid-template-columns:1fr 1fr;gap:32px;margin:22px 0 30px}
.sides h2{margin:0 0 4px;font-size:13px;font-weight:500;color:#5A6478}.sides b{font-size:15px}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th{text-align:left;font-weight:500;font-size:12.5px;color:#5A6478;border-bottom:1px solid #CBD2CE;padding:8px 10px 8px 0}
td{border-bottom:1px solid #E2E6E3;padding:9px 10px 9px 0;vertical-align:top}.n{text-align:right;white-space:nowrap}
th:last-child,td:last-child{padding-right:0}thead{display:table-header-group}tr{break-inside:avoid}
.total{display:flex;justify-content:space-between;align-items:end;margin:26px 0;gap:24px}
.total strong{font-size:34px;letter-spacing:-.03em;line-height:1;font-variant-numeric:tabular-nums}
.void{border:2px solid #B42318;color:#B42318;padding:6px 12px;font-weight:600;display:inline-block;margin-bottom:16px}
s{color:#5A6478}.wide td,.wide th{font-size:12px;padding-top:5px;padding-bottom:5px}
@page{size:A4;margin:14mm}
@media print{body{background:#fff}.page{border:0;margin:0;padding:0;width:auto;min-height:0}}
"""


def page(title, body):
    return (f'<!doctype html><html lang="pl"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{e(title)}</title><style>{CSS}</style></head>'
            f'<body><div class="page">{body}</div></body></html>').encode()


def document(doc: dict) -> bytes:
    snap = json.loads(doc["snapshot"])
    s, b = snap["seller"], snap["sale"]
    name = {"rachunek": "Rachunek", "faktura": "Faktura"}[doc["kind"]]
    lines = lambda *xs: "".join(f"<br>{e(x)}" for x in xs if x)
    left = snap["amount"] - snap["paid"]
    acc = f"<br>Rachunek bankowy: {e(s['seller_account'])}" if s["seller_account"] and left > 0 else ""
    pay = "Zapłacono w całości" if left <= 0 else f"Do zapłaty: {money(left)} zł"
    vat = '<p class="muted">Sprzedawca korzysta ze zwolnienia z VAT (art. 113 ust. 1 i 9 ustawy o VAT).</p>' \
        if doc["kind"] == "faktura" else ""
    void = '<div class="void">ANULOWANY</div>' if doc["cancelled_at"] else ""
    return page(f"{name} {doc['number']}", f"""{void}
<div class="top"><h1>{name} nr {e(doc['number'])}</h1>
<div class="dates"><span class="muted">Data wystawienia:</span> {pl(doc['issued'])}<br>
<span class="muted">Data sprzedaży:</span> {pl(b['date'])}</div></div>
<div class="sides"><div><h2>Sprzedawca</h2><b>{e(s['seller_name'])}</b>
{lines(s['seller_address'], s['seller_nip'] and 'NIP: ' + s['seller_nip'], s['seller_contact'])}</div>
<div><h2>Nabywca</h2><b>{e(b['client'])}</b>{lines(b['client_address'], b['client_nip'] and 'NIP: ' + b['client_nip'])}</div></div>
<table><thead><tr><th>Nazwa</th><th class="n">Ilość</th><th class="n">Cena</th><th class="n">Wartość</th></tr></thead>
<tbody><tr><td>{e(b['description'])}</td><td class="n">1</td><td class="n">{money(snap['amount'])} zł</td>
<td class="n">{money(snap['amount'])} zł</td></tr></tbody></table>
<div class="total"><div>{pay}{acc}</div><div class="n"><span class="muted">Razem</span><br><strong>{money(snap['amount'])} zł</strong></div></div>
{vat}""")


def ledger(year: int, rows: list[dict], seller: str) -> bytes:
    trs = []
    for r in rows:
        w = (lambda x: f"<s>{x}</s>") if not r["counts"] else (lambda x: x)
        desc = e(r["description"]) if r["type"] == "sale" else f"{e(r['kind'].capitalize())}: {e(r['description'])}"
        trs.append(f"<tr><td>{r['lp'] or '—'}</td><td>{pl(r['date'])}</td><td>{w(desc)}</td><td>{e(r['docs'])}</td>"
                   f"<td class='n'>{w(money(r['amount']))}</td><td class='n'>{money(r['run_q'])}</td>"
                   f"<td class='n'>{money(r['run_y'])}</td></tr>")
    return page(f"Ewidencja sprzedaży {year}", f"""<div class="top"><h1>Ewidencja sprzedaży {year}</h1>
<div class="dates">{e(seller)}<br><span class="muted">Kwoty w zł</span></div></div>
<table class="wide"><thead><tr><th>Lp.</th><th>Data</th><th>Opis</th><th>Dokument</th><th class="n">Kwota</th>
<th class="n">Narastająco kwartał</th><th class="n">Narastająco rok</th></tr></thead><tbody>{''.join(trs)}</tbody></table>""")
