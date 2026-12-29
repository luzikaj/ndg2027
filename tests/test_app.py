"""python3 -m unittest -v"""
import base64
import json
import sqlite3
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

from ewidencja import rules, store
from ewidencja.server import make_handler
from ewidencja.store import Invalid, Store


def at(iso):
    return mock.patch.object(store, "now", lambda: store.datetime.fromisoformat(iso + "T12:00:00"))


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.s = Store(":memory:")
        p = at("2027-12-31")
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.s.close)

    def sale(self, d, amount, **kw):
        return self.s.add_sale({"date": d, "amount": amount, "description": "Portret", "client": "Anna Test", **kw})

    def test_money(self):
        self.assertEqual(store.cents("1 234,5"), 123450)
        self.assertEqual(store.cents("0,29"), 29)
        for bad in ("", "0", "-5", "1,234", "abc", "1e3", None, "²"):
            with self.assertRaises(Invalid, msg=bad):
                store.cents(bad)

    def test_limits(self):
        self.assertEqual(self.s.limit(2026), 1081350)
        self.assertEqual(self.s.limit(2027), 1113750)
        self.assertIsNone(self.s.limit(2025))

    def test_limit_boundary_and_crossing(self):
        self.sale("2027-01-10", "11137,50")
        self.assertIsNone(self.s.quarters(2027)[0]["crossed"])     # dokładnie limit = jeszcze w limicie
        self.sale("2027-03-30", "0,01")
        q = self.s.quarters(2027)[0]
        self.assertEqual((q["crossed"], q["ceidg_until"], q["left"]), ("2027-03-30", "2027-04-06", -1))
        self.sale("2027-04-01", "100")                             # nowy kwartał od zera
        self.assertEqual(self.s.quarters(2027)[1]["used"], 10000)

    def test_refund_later_does_not_undo_crossing(self):
        i = self.sale("2027-01-10", "12000", paid=True)
        self.s.add_adjustment(i, {"date": "2027-02-01", "amount": "2000", "kind": "zwrot"})
        q = self.s.quarters(2027)[0]
        self.assertEqual((q["used"], q["crossed"]), (1000000, "2027-01-10"))

    def test_refund_in_next_quarter(self):
        i = self.sale("2027-03-30", "500", paid=True)
        self.s.add_adjustment(i, {"date": "2027-04-02", "amount": "200", "kind": "zwrot"})
        q = self.s.quarters(2027)
        self.assertEqual((q[0]["used"], q[1]["used"]), (50000, 0))
        self.assertEqual(self.s.year(2027)["revenue"], 30000)

    def test_due_vs_received(self):
        i = self.sale("2026-12-20", "400")
        self.s.add_payment(i, {"date": "2027-01-05", "amount": "400"})
        self.assertEqual(self.s.quarters(2026)[3]["used"], 40000)
        self.assertEqual((self.s.year(2026)["revenue"], self.s.year(2027)["revenue"]), (0, 40000))
        with self.assertRaises(Invalid):
            self.s.add_payment(i, {"date": "2027-01-05", "amount": "1"})

    def test_discount_unpaid_makes_no_refund(self):
        i = self.sale("2027-05-01", "300")
        self.s.add_adjustment(i, {"date": "2027-05-02", "amount": "50", "kind": "bonifikata"})
        s = self.s.sale(i)
        self.assertEqual((s["due"], s["paid"], s["payments"]), (25000, 0, []))

    def test_void(self):
        i = self.sale("2027-05-01", "300")
        self.sale("2027-05-02", "10")
        self.s.void_sale(i, {"reason": "pomyłka"})
        rows = self.s.ledger(2027)
        self.assertEqual([(r["lp"], r["run_q"]) for r in rows], [(None, 0), (1, 1000)])
        with self.assertRaises(Invalid):
            self.s.edit_sale(i, {})
        with self.assertRaises(Invalid):
            self.s.void_sale(self.sale("2027-05-03", "10", paid=True), {"reason": "x"})

    def test_cash_register(self):
        self.s.save_settings({"start_date": "2027-07-02"})
        self.assertEqual(self.s.cash_register(2027)["limit"], round(2000000 * 183 / 365))
        self.sale("2027-07-10", "9000", client_type="firm")
        self.sale("2027-08-10", "10027,41")
        r = self.s.cash_register(2027)
        self.assertEqual((r["used"], r["crossed"], r["required_from"]), (1002741, "2027-08-10", "2027-11-01"))
        self.assertEqual(rules.cash_register_from("2027-11-15"), "2028-02-01")

    def test_bank_payments_exempt_from_register(self):
        self.sale("2027-01-05", "11000", paid=True, method="BLIK")
        self.sale("2027-04-05", "11000", paid=True, method="przelew")
        with at("2027-04-10"):
            k = self.s.cash_register(2027)
            self.assertEqual((k["crossed"], k["other"]), ("2027-04-05", 0))
            self.assertIn("nadal zwolnione", str(self.s.alerts()))
            self.sale("2027-04-06", "50", paid=True, method="gotówka")
            i = self.sale("2027-04-07", "80", paid=True, method="przelew", goods=True)
            self.s.add_adjustment(i, {"date": "2027-04-08", "amount": "30", "kind": "zwrot"})
            self.assertEqual(self.s.cash_register(2027)["other"], 10000)
            self.assertIn("100,00", str(self.s.alerts()))

    def test_upgrade_from_010(self):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.db")
            old = sqlite3.connect(p)
            old.executescript(store.SCHEMA)
            old.execute("INSERT INTO sales(date,description,amount,created_at) VALUES('2027-01-02','x',100,'2027-01-02')")
            old.commit()
            old.close()
            for _ in range(2):
                s = Store(p)
                self.assertEqual((s.ledger(2027)[0]["goods"], s.quarters(2027)[0]["used"]), (0, 100))
                s.close()

    def test_documents(self):
        i = self.sale("2027-05-01", "300")
        with self.assertRaises(Invalid):
            self.s.issue(i, {"kind": "rachunek"})
        self.s.save_settings({"seller_name": "Jan Test"})
        d = self.s.issue(i, {"kind": "rachunek", "issued": "2027-05-02"})
        self.assertEqual(self.s.one("documents", d)["number"], "R/1/2027")
        with self.assertRaises(Invalid):
            self.s.edit_sale(i, {"date": "2027-05-01", "amount": "1", "description": "x"})
        self.s.cancel_document(d)
        d2 = self.s.issue(i, {"kind": "rachunek", "issued": "2027-05-02"})
        self.assertEqual(self.s.one("documents", d2)["number"], "R/2/2027")

    def test_sale_with_document(self):
        i = self.sale("2027-05-01", "300", document="faktura", seller_name="Jan Test")
        self.assertEqual(self.s.sale(i)["documents"][0]["number"], "F/1/2027")
        self.assertEqual(self.s.settings()["seller_name"], "Jan Test")
        j = self.sale("2027-05-02", "10", client="")
        self.s.issue(j, {"kind": "rachunek", "client": "Ewa", "client_address": "Łódź"})
        self.assertEqual(self.s.sale(j)["client"], "Ewa")
        with self.assertRaises(Invalid):
            self.sale("2027-05-02", "10", document="faktura", client_type="firm")

    def test_ksef(self):
        self.s.save_settings({"seller_name": "Jan Test"})
        a = self.sale("2026-12-10", "300", client_type="firm", client_nip="5260250274")
        self.s.issue(a, {"kind": "faktura", "issued": "2026-12-31"})
        b = self.sale("2027-01-02", "300", client_type="firm")
        with self.assertRaises(Invalid):
            self.s.issue(b, {"kind": "faktura", "issued": "2027-01-02"})
        self.s.issue(b, {"kind": "ksef", "issued": "2027-01-02", "number": "123"})
        with self.assertRaises(Invalid):
            store.nip("5260250275")

    def test_tax(self):
        self.assertEqual(rules.tax(3000000), 0)
        self.assertEqual(rules.tax(12000000), 1080000)
        self.assertEqual(rules.tax(13000000), 1400000)
        self.sale("2027-01-02", "1000", paid=True)
        self.s.add_cost({"date": "2027-02-02", "vendor": "X", "category": "inne", "amount": "200"})
        y = self.s.year(2027, 5000000)
        self.assertEqual((y["income"], y["tax"], y["keep_until"]), (80000, 9600, "2033-12-31"))

    def test_foreign_service_alert(self):
        self.s.add_cost({"date": "2027-11-10", "vendor": "Meta", "category": "reklama", "amount": "500",
                         "foreign_service": True})
        with at("2027-12-10"):
            self.assertTrue(any("25.12.2027" in a["text"] for a in self.s.alerts()))
        with at("2027-12-26"):
            self.assertFalse(any("VAT-9M" in a["text"] for a in self.s.alerts()))

    def test_january_still_warns_about_last_quarter(self):
        self.sale("2026-12-30", "11000")
        with at("2027-01-02"):
            self.assertTrue(any("CEIDG: 06.01.2027" in a["text"] for a in self.s.alerts()))

    def test_csv_formula(self):
        self.sale("2027-01-02", "10", client="=HYPERLINK(1)")
        self.assertIn("'=HYPERLINK", self.s.export("ewidencja", 2027).decode())

    def test_future_date(self):
        with self.assertRaises(Invalid):
            self.sale("2028-01-01", "10")


class WebTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = Store(":memory:")
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.st, "admin", "hasło"))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.st.close()

    def req(self, path, method="GET", obj=None, auth="admin:hasło", xrw=True, raw=None):
        h = {"Authorization": "Basic " + base64.b64encode(auth.encode()).decode()} if auth else {}
        if xrw:
            h["X-Requested-With"] = "ewidencja"
        data = raw if raw is not None else json.dumps(obj).encode() if obj is not None else None
        r = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}{path}", data, h, method=method)
        try:
            with urllib.request.urlopen(r, timeout=10) as x:
                return x.status, x.read(), x.headers
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read(), e.headers

    def test_auth(self):
        self.assertEqual(self.req("/healthz", auth=None)[0], 200)
        for a in (None, "admin:zle", "x"):
            self.assertEqual(self.req("/api/state", auth=a)[0], 401)
        self.assertEqual(self.req("/")[0], 200)

    def test_csrf(self):
        self.assertEqual(self.req("/api/sales", "POST", {}, xrw=False)[0], 403)

    def test_flow(self):
        code, body, _ = self.req("/api/sales", "POST", {"date": store.today(), "amount": "120", "paid": True,
                                 "description": "<b>Tarot</b>", "client": "Ewa <script>"})
        self.assertEqual(code, 200)
        i = json.loads(body)["id"]
        self.req("/api/settings", "PUT", {"seller_name": "Jan Test"})
        code, body, _ = self.req(f"/api/sales/{i}/documents", "POST", {"kind": "rachunek"})
        self.assertEqual(code, 200, body)
        code, page, _ = self.req(f"/druk/dokument/{json.loads(body)['id']}")
        self.assertIn("Zapłacono w całości", page.decode())
        self.assertNotIn(b"<script>", page)
        for p in ("/druk/ewidencja", "/api/export/ewidencja.csv", "/api/export/wplaty.csv", "/api/export/koszty.csv",
                  "/api/year?other=50000", "/api/duties", "/api/documents", f"/api/sales/{i}"):
            self.assertEqual(self.req(p)[0], 200, p)
        self.assertEqual(self.req("/api/sales", "POST", {"date": "zła"})[0], 400)
        self.assertEqual(self.req("/api/sales/99999")[0], 400)
        self.assertEqual(self.req("/api/nic", "POST", {})[0], 404)

    def test_files_and_backup(self):
        _, b, _ = self.req("/api/costs", "POST", {"date": store.today(), "vendor": "V", "category": "inne", "amount": "5"})
        c = json.loads(b)["id"]
        code, b, _ = self.req(f"/api/costs/{c}/files?name=x.html", "POST", raw=b"<script>1</script>")
        self.assertEqual(code, 200)
        _, data, h = self.req(f"/api/files/{json.loads(b)['id']}")
        self.assertTrue(h["Content-Disposition"].startswith("attachment"))
        self.assertEqual(self.req(f"/api/costs/{c}", "DELETE")[0], 200)
        _, data, _ = self.req("/api/backup")
        db = sqlite3.connect(":memory:")
        db.deserialize(data)
        self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        db.close()


if __name__ == "__main__":
    unittest.main()
