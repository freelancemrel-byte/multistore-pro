import os, sys, tempfile, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["MULTISTORE_DB"] = os.path.join(tempfile.mkdtemp(), "online.db")
import uvicorn
from backend.server import app
from core.api_client import ApiClient

config = uvicorn.Config(app, host="127.0.0.1", port=8791, log_level="error")
server = uvicorn.Server(config)
threading.Thread(target=server.run, daemon=True).start()
for _ in range(50):
    if server.started: break
    time.sleep(0.2)

# SHOP frontend (cashier PC)
shop = ApiClient("http://127.0.0.1:8791")
assert shop.login("cashier", "cashier123")["role"] == "Cashier"
rice = shop.product_by_barcode("8901001000011")
sale = shop.sale(2, [{"product_id": rice["id"], "name": rice["name"], "qty": 1, "rate": 649, "gst_rate": 5}],
                 0, 649, "UPI", 3)
assert sale["total"] == 649
# STORE frontend (store PC) sees same stock, transfers
store = ApiClient("http://127.0.0.1:8791")
assert store.login("store", "store123")
assert [p for p in store.branch_inventory(2) if p["id"]==rice["id"]][0]["qty"] == 24
store.transfer(1, 2, [{"product_id": rice["id"], "qty": 10}], 2)
assert [p for p in store.branch_inventory(2) if p["id"]==rice["id"]][0]["qty"] == 34
# OFFICE frontend (admin PC) reports
office = ApiClient("http://127.0.0.1:8791")
assert office.login("admin", "admin123")
d = office.dashboard(); assert d["today_sales"]["c"] == 1 and d["today_sales"]["v"] == 649
assert office.sales_report("2000-01-01", "2999-01-01")[0]["invoice_no"] == sale["invoice_no"]
# wrong password + role protection
bad = ApiClient("http://127.0.0.1:8791"); assert bad.login("admin", "nope") is None
try:
    shop.add_branch("Hack", "Shop", ""); raise AssertionError("cashier added branch!")
except RuntimeError: pass
print("ONLINE TESTS PASSED - Store/Shop/Office connected")
