"""Online client: desktop app ka wahi interface, lekin data central server se.
config.json mein {"api_url": "https://your-server"} daalo — Store/Shop/Office
teeno PCs ek hi online database se jud jayenge."""
import requests

class ApiClient:
    def __init__(self, base_url):
        # Security: internet par http = password/token raste mein padhe ja sakte hain.
        # Sirf localhost / local network (192.168, 10., 172.16-31) par http allowed.
        from urllib.parse import urlparse
        u = urlparse(base_url)
        host = u.hostname or ""
        local = host in ("localhost", "127.0.0.1") or host.startswith(("192.168.", "10.")) or \
            (host.startswith("172.") and host.split(".")[1].isdigit() and 16 <= int(host.split(".")[1]) <= 31)
        if u.scheme != "https" and not local:
            raise RuntimeError(
                "config.json mein api_url HTTPS hona chahiye (http sirf local network ke liye). "
                "Server par HTTPS lagayein, warna password surakshit nahi rahega.")
        self.base = base_url.rstrip("/")
        self.token = None
        self._settings = {}

    def _h(self): return {"Authorization": f"Bearer {self.token}"} if self.token else {}
    def _get(self, path, **params):
        r = requests.get(self.base + path, headers=self._h(), params=params, timeout=20)
        if not r.ok: raise RuntimeError(r.json().get("detail", r.text))
        return r.json()
    def _post(self, path, body):
        r = requests.post(self.base + path, headers=self._h(), json=body, timeout=20)
        if not r.ok: raise RuntimeError(r.json().get("detail", r.text))
        return r.json()

    def login(self, username, password):
        try:
            d = self._post("/api/login", {"username": username, "password": password})
        except Exception:
            return None
        self.token = d["token"]; self._settings = self._get("/api/settings")
        return d["user"]

    def setting(self, key, default=""): return self._settings.get(key, default)
    def set_setting(self, key, value):
        self._post("/api/settings", {"key": key, "value": value}); self._settings[key] = value
    def dashboard(self): return self._get("/api/dashboard")
    def branches_list(self): return self._get("/api/branches")
    def branch_by_id(self, bid):
        return next((b for b in self.branches_list() if b["id"] == bid), None)
    def products(self, search=""): return self._get("/api/products", search=search)
    def product_by_barcode(self, code):
        try: return self._get(f"/api/products/barcode/{code}")
        except Exception: return None
    def add_product(self, d, opening=None, branch_id=1, user_id=1):
        return self._post("/api/products", {**d, "opening": opening or 0, "branch_id": branch_id})["id"]
    def branch_inventory(self, branch_id, search=""):
        return self._get(f"/api/stock/{branch_id}", search=search)
    def ledger(self, limit=200): return self._get("/api/ledger")
    def purchase(self, branch_id, supplier_id, items, paid, user_id, bill_no=""):
        return self._post("/api/purchase", {"branch_id": branch_id, "supplier_id": supplier_id,
                          "items": items, "paid": paid, "bill_no": bill_no})["id"]
    def transfer(self, from_b, to_b, items, user_id):
        return self._post("/api/transfer", {"from_branch": from_b, "to_branch": to_b,
                          "items": items})["transfer_no"]
    def sale(self, branch_id, items, discount, paid, payment_mode, user_id, customer_id=None):
        return self._post("/api/sale", {"branch_id": branch_id, "items": items, "discount": discount,
                          "paid": paid, "payment_mode": payment_mode, "customer_id": customer_id})
    def sales_report(self, d1, d2, branch_id=None): return self._get("/api/sales", d1=d1, d2=d2)
    def sale_items(self, sale_id): return self._get(f"/api/sales/{sale_id}/items")
    def gst_report(self, d1, d2): return self._get("/api/reports/gst", d1=d1, d2=d2)
    def stock_valuation(self): return self._get("/api/reports/stock-valuation")
    def profit_report(self, d1, d2): return self._get("/api/reports/profit", d1=d1, d2=d2)
    def customers(self): return self._get("/api/customers")
    def suppliers(self): return self._get("/api/suppliers")
    def customer_by_id(self, cid): return self._get(f"/api/customers/{cid}")
    def add_party(self, table, name, phone, address):
        return self._post(f"/api/{table}", {"name": name, "phone": phone, "address": address})["id"]
    def add_expense(self, branch_id, category, amount, note, user_id):
        return self._post("/api/expenses", {"branch_id": branch_id, "category": category,
                          "amount": amount, "note": note})["id"]
    def expenses_list(self): return self._get("/api/expenses")
    def add_branch(self, name, type_, address):
        return self._post("/api/branches", {"name": name, "type": type_, "address": address})["id"]
    def add_user(self, name, username, password, role, branch_id):
        return self._post("/api/users", {"name": name, "username": username, "password": password,
                          "role": role, "branch_id": branch_id})["id"]
    def users_list(self): return self._get("/api/users")
    def get_organization(self): return self._get("/api/organization")
    def save_organization(self, org):
        r = requests.put(self.base + "/api/organization", headers=self._h(), json=org, timeout=30)
        if not r.ok: raise RuntimeError(r.json().get("detail", r.text))
        self._settings = self._get("/api/settings")
        return r.json()
    def change_password(self, user_id, current, new):
        return self._post("/api/change-password", {"current": current, "new": new})
    def update_product(self, pid, d):
        r = requests.put(self.base + f"/api/products/{pid}", headers=self._h(), json=d, timeout=20)
        if not r.ok: raise RuntimeError(r.json().get("detail", r.text))
        return r.json()["id"]
    def delete_product(self, pid):
        r = requests.delete(self.base + f"/api/products/{pid}", headers=self._h(), timeout=20)
        if not r.ok: raise RuntimeError(r.json().get("detail", r.text))
        return True
    def adjust_stock(self, pid, branch, new_qty, user_id, reason="Manual adjustment"):
        return self._post("/api/stock/adjust", {"product_id": pid, "branch_id": branch,
                          "new_qty": new_qty, "reason": reason})["balance"]
    def record_payment(self, table, party_id, amount):
        return self._post(f"/api/{table}/{party_id}/payment", {"amount": amount})
    def sale_by_id(self, sale_id): return self._get(f"/api/sales/{sale_id}")
    def backup(self, dest): raise RuntimeError("Online mode mein backup server par hota hai (data/multistore.db copy karein).")
