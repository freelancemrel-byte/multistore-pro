"""Har UI feature ko online backend ke through test karta hai - koi dummy nahi."""
import os, sys, tempfile, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["MULTISTORE_DB"] = os.path.join(tempfile.mkdtemp(), "all.db")
import uvicorn
from backend.server import app
from core.api_client import ApiClient
from core import printing

cfg = uvicorn.Config(app, host="127.0.0.1", port=8795, log_level="error")
srv = uvicorn.Server(cfg); threading.Thread(target=srv.run, daemon=True).start()
for _ in range(50):
    if srv.started: break
    time.sleep(0.2)
admin = ApiClient("http://127.0.0.1:8795"); assert admin.login("admin", "admin123")
n = 0
def ok(name): 
    global n; n += 1; print(f"  ✔ {name}")

# Dashboard / branches / organization / settings
assert admin.dashboard()["products"] == 5; ok("dashboard")
assert len(admin.branches_list()) == 3; ok("branches list")
admin.save_organization({"name": "Test Retail", "gstin": "10ABCDE1234F1Z5", "currency": "Rs."})
assert admin.get_organization()["name"] == "Test Retail"; ok("organization save/read")
admin.set_setting("invoice_footer", "Thanks!"); ok("settings save")

# Products CRUD
pid = admin.add_product({"name": "Sugar 1kg", "sku": "SUG1", "barcode": printing.generate_barcode(),
                         "category": "Grocery", "gst_rate": 5, "purchase_price": 40,
                         "sale_price": 55, "mrp": 60}, opening=50, branch_id=1, user_id=1)
assert admin.product_by_barcode(admin.products("Sugar")[0]["barcode"])["id"] == pid; ok("product add + barcode lookup")
admin.update_product(pid, {"name": "Sugar 1kg Premium", "sku": "SUG1",
    "barcode": admin.products("Sugar")[0]["barcode"], "sale_price": 59, "purchase_price": 42,
    "mrp": 65, "gst_rate": 5, "category": "Grocery"})
assert admin.products("Premium")[0]["sale_price"] == 59; ok("product edit")

# Purchase / transfer / adjust / ledger / branch stock
sup_id = admin.add_party("suppliers", "Wholesale Traders", "999", "Market")
admin.purchase(1, sup_id, [{"product_id": pid, "qty": 100, "rate": 42}], 2000, 1, "BILL-1")
assert [p for p in admin.branch_inventory(1) if p["id"] == pid][0]["qty"] == 150; ok("purchase + stock in")
admin.transfer(1, 2, [{"product_id": pid, "qty": 30}], 1)
assert [p for p in admin.branch_inventory(2) if p["id"] == pid][0]["qty"] == 30; ok("branch transfer")
admin.adjust_stock(pid, 2, 28, 1, "Damage")
assert [p for p in admin.branch_inventory(2) if p["id"] == pid][0]["qty"] == 28; ok("stock adjustment")
assert len(admin.ledger()) > 5; ok("stock ledger")

# POS sale + reprint data + reports
cust_id = admin.add_party("customers", "Ramesh", "888", "Town")
sale = admin.sale(2, [{"product_id": pid, "name": "Sugar 1kg Premium", "qty": 2, "rate": 59, "gst_rate": 5}],
                  8, 50, "Cash", 1, cust_id)
assert sale["total"] == 110; ok("POS sale")
assert admin.sale_by_id(sale["id"])["invoice_no"] == sale["invoice_no"]
assert len(admin.sale_items(sale["id"])) == 1; ok("invoice reprint data")
assert admin.sales_report("2000-01-01", "2999-01-01"); ok("sales report")
assert admin.gst_report("2000-01-01", "2999-01-01"); ok("GST report")
assert admin.stock_valuation(); ok("stock valuation")
assert admin.profit_report("2000-01-01", "2999-01-01"); ok("profit report")

# Parties payment (udhaar)
cust = admin.customer_by_id(cust_id); assert cust["balance"] == 60
admin.record_payment("customers", cust_id, 60)
assert admin.customer_by_id(cust_id)["balance"] == 0; ok("customer payment")
admin.record_payment("suppliers", sup_id, 1000); ok("supplier payment")

# Expenses / branches / users / password
admin.add_expense(2, "Rent", 5000, "June", 1); assert admin.expenses_list(); ok("expenses")
bid = admin.add_branch("New Shop", "Shop", "Station Road"); assert bid; ok("add branch")
uid = admin.add_user("New Cashier", "cashier2", "password123", "Cashier", 2)
assert any(u["id"] == uid for u in admin.users_list()); ok("add user + list")
admin.change_password(1, "admin123", "newadmin123")
assert ApiClient("http://127.0.0.1:8795").login("admin", "newadmin123"); ok("change password")

# Labels + invoice + report PDFs from online data
prods = admin.products()
assert os.path.getsize(printing.labels_pdf(admin, prods[:2], 2)) > 1000; ok("label print PDF")
branch = admin.branch_by_id(2)
assert os.path.getsize(printing.invoice_pdf(admin, sale, admin.sale_items(sale["id"]), branch)) > 1000
ok("invoice print PDF")
assert os.path.getsize(printing.report_pdf(admin, "Sales", ["Invoice"], [(sale["invoice_no"],)])) > 1000
ok("report print PDF")

# Delete product
admin.delete_product(pid)
assert not admin.products("Premium"); ok("product delete")
print(f"ALL {n} FEATURES WORKING - koi dummy nahi")
