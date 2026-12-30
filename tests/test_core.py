import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from core.db import DB
from core import printing

tmp = tempfile.mkdtemp()
db = DB(os.path.join(tmp, "test.db"))
assert db.login("admin", "admin123")["role"] == "Admin"
assert db.login("admin", "wrong") is None
prods = db.products(); assert len(prods) == 5, prods
rice = db.product_by_barcode("8901001000011"); assert rice["name"].startswith("Basmati")
assert db.stock_at(rice["id"], 2) == 25
# transfer store->shop
db.transfer(1, 2, [{"product_id": rice["id"], "qty": 10}], 1)
assert db.stock_at(rice["id"], 1) == 90 and db.stock_at(rice["id"], 2) == 35
# purchase
db.purchase(1, None, [{"product_id": rice["id"], "qty": 20, "rate": 520}], 10400, 1)
assert db.stock_at(rice["id"], 1) == 110
# POS sale
sale = db.sale(2, [{"product_id": rice["id"], "name": rice["name"], "qty": 2, "rate": 649, "gst_rate": 5}],
               discount=98, paid=1500, payment_mode="Cash", user_id=3)
assert sale["total"] == 1200 and db.stock_at(rice["id"], 2) == 33
# oversell blocked + rollback
try:
    db.sale(2, [{"product_id": rice["id"], "name": rice["name"], "qty": 9999, "rate": 649, "gst_rate": 5}], 0, 0, "Cash", 3)
    raise AssertionError("oversell allowed!")
except ValueError:
    pass
assert db.stock_at(rice["id"], 2) == 33
# barcode generation valid EAN-13
code = printing.generate_barcode()
assert len(code) == 13 and printing.ean13_check_digit(code[:12]) == code[12]
# PDFs: labels, invoice, report
branch = db.one("SELECT * FROM branches WHERE id=2")
items = db.q("SELECT * FROM sale_items WHERE sale_id=?", (sale["id"],))
for path in [printing.labels_pdf(db, prods[:3], copies_each=2),
             printing.invoice_pdf(db, sale, items, branch),
             printing.report_pdf(db, "Sales", ["Invoice","Total"], [(sale["invoice_no"], sale["total"])])]:
    assert os.path.getsize(path) > 1000, path
d = db.dashboard(); assert d["today_sales"]["c"] == 1
assert db.gst_report("2000-01-01", "2999-01-01")
print("ALL TESTS PASSED")
