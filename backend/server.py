"""MultiStore Pro ONLINE backend (FastAPI + Python).
Ek central server teeno frontends ko jodta hai:
  Store (inventory) + Shop (POS) + Office (reports) — sab PCs isi API se baat karte hain.
Run:  uvicorn backend.server:app --host 0.0.0.0 --port 8000
Auth: JWT (login -> token). Roles: Admin/Manager/Cashier/StoreKeeper.
DB: SQLite by default (data/multistore.db); bade setup ke liye VPS par chalao.
"""
import os, sys, datetime, secrets, hashlib, hmac, base64, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fastapi import FastAPI, Depends, HTTPException, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from core.db import DB

# --- Security hardening ---
# Docs sirf tab jab MULTISTORE_DOCS=1 (production mein band)
app = FastAPI(title="MultiStore Pro API", version="1.0",
              docs_url="/docs" if os.environ.get("MULTISTORE_DOCS") == "1" else None,
              redoc_url=None, openapi_url="/openapi.json" if os.environ.get("MULTISTORE_DOCS") == "1" else None)
# CORS: sirf apne frontends. MULTISTORE_CORS="https://shop.example.com" set karein.
_cors = [o.strip() for o in os.environ.get("MULTISTORE_CORS", "").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=_cors or ["http://localhost", "http://127.0.0.1"],
                   allow_methods=["GET", "POST", "PUT"], allow_headers=["Authorization", "Content-Type"])

@app.middleware("http")
async def security_headers(request, call_next):
    # Body size limit (logo ke liye 1MB tak)
    if int(request.headers.get("content-length") or 0) > 1_500_000:
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail": "Request too large"}, status_code=413)
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Cache-Control"] = "no-store"
    return resp

db = DB(os.environ.get("MULTISTORE_DB") or None)

def _load_secret():
    s = os.environ.get("MULTISTORE_SECRET", "")
    if len(s) >= 32 and "change-this" not in s:
        return s
    # Kamzor/default secret kabhi use nahi hoga: generate karke data folder mein rakho
    import pathlib
    path = pathlib.Path(os.environ.get("MULTISTORE_DB") or "data/multistore.db").parent / ".api-secret"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return path.read_text().strip()
    generated = secrets.token_hex(48)
    path.write_text(generated)
    try: path.chmod(0o600)
    except Exception: pass
    print("[MultiStore] MULTISTORE_SECRET set nahi hai - secure secret generate karke save kiya.")
    return generated

SECRET = _load_secret()

# Login rate limit: 10 galat koshish / 15 minute per IP+username
import time as _time
_login_fails = {}
def _login_blocked(key):
    now = _time.time()
    _login_fails[key] = [x for x in _login_fails.get(key, []) if now - x < 900]
    return len(_login_fails[key]) >= 10
def _login_failed(key):
    if len(_login_fails) > 5000: _login_fails.clear()
    _login_fails.setdefault(key, []).append(_time.time())

# ---- simple JWT (HS256) ----
def make_token(user):
    payload = {"id": user["id"], "name": user["name"], "role": user["role"],
               "branch_id": user.get("branch_id"),
               "exp": int((datetime.datetime.now() + datetime.timedelta(days=7)).timestamp())}
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    sig = hmac.new(SECRET.encode(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"

def current_user(authorization: str = Header(default="")):
    try:
        body, sig = authorization.replace("Bearer ", "").split(".")
        expected = hmac.new(SECRET.encode(), body.encode(), hashlib.sha256).hexdigest()
        if not secrets.compare_digest(sig, expected): raise ValueError
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if payload["exp"] < datetime.datetime.now().timestamp(): raise ValueError
        fresh = db.one("SELECT id,name,role,branch_id,active FROM users WHERE id=?", (payload["id"],))
        if not fresh or not fresh["active"]: raise ValueError
        return fresh  # role/branch hamesha database se - purana token kaam nahi karega
    except Exception:
        raise HTTPException(401, "Login required / session expired")

def require(*roles):
    def dep(user=Depends(current_user)):
        if roles and user["role"] not in roles:
            raise HTTPException(403, f"Role {user['role']} cannot do this")
        return user
    return dep

class LoginIn(BaseModel): username: str; password: str
class ProductIn(BaseModel):
    name: str; sku: str; barcode: str; category: str = ""; unit: str = "pcs"
    hsn: str = ""; gst_rate: float = 0; purchase_price: float = 0
    sale_price: float = 0; mrp: float = 0; min_stock: float = 5
    opening: float = 0; branch_id: int = 1
class ItemIn(BaseModel):
    product_id: int; name: str = ""; qty: float; rate: float = 0; gst_rate: float = 0
class PurchaseIn(BaseModel):
    branch_id: int; supplier_id: int | None = None; items: list[ItemIn]
    paid: float = 0; bill_no: str = ""
class TransferIn(BaseModel): from_branch: int; to_branch: int; items: list[ItemIn]
class SaleIn(BaseModel):
    branch_id: int; items: list[ItemIn]; discount: float = 0; paid: float = 0
    payment_mode: str = "Cash"; customer_id: int | None = None
class PartyIn(BaseModel): name: str; phone: str = ""; address: str = ""
class ChangePasswordIn(BaseModel): current: str; new: str
class AdjustIn(BaseModel): product_id: int; branch_id: int; new_qty: float; reason: str = "Manual adjustment"
class PaymentIn(BaseModel): amount: float
class ExpenseIn(BaseModel): branch_id: int; category: str; amount: float; note: str = ""
class BranchIn(BaseModel): name: str; type: str; address: str = ""
class UserIn(BaseModel): name: str; username: str; password: str; role: str; branch_id: int
class SettingIn(BaseModel): key: str; value: str
class OrganizationIn(BaseModel):
    name: str = ""; tagline: str = ""; logo: str = ""; address: str = ""
    city: str = ""; state: str = ""; country: str = ""; pincode: str = ""
    phone: str = ""; email: str = ""; website: str = ""; gstin: str = ""
    pan: str = ""; license: str = ""; bank_details: str = ""
    currency: str = "Rs."; invoice_footer: str = ""; brand_color: str = ""

@app.get("/api/health")
def health():
    return {"ok": True}

@app.post("/api/login")
def login(body: LoginIn, request: Request):
    key = f"{request.client.host if request.client else '?'}:{body.username.lower()}"
    if _login_blocked(key):
        raise HTTPException(429, "Too many failed logins. Try after 15 minutes.")
    user = db.login(body.username, body.password)
    if not user:
        _login_failed(key)
        raise HTTPException(401, "Wrong username or password")
    _login_fails.pop(key, None)
    return {"token": make_token(user), "user": user}

@app.get("/api/dashboard")
def dashboard(user=Depends(current_user)): return db.dashboard()

@app.get("/api/branches")
def branches(user=Depends(current_user)): return db.branches_list()

@app.post("/api/branches")
def add_branch(body: BranchIn, user=Depends(require("Admin"))):
    return {"id": db.add_branch(body.name, body.type, body.address)}

@app.get("/api/products")
def products(search: str = "", user=Depends(current_user)): return db.products(search)

@app.get("/api/products/barcode/{code}")
def by_barcode(code: str, user=Depends(current_user)):
    p = db.product_by_barcode(code)
    if not p: raise HTTPException(404, "Product not found")
    return p

@app.post("/api/products")
def add_product(body: ProductIn, user=Depends(require("Admin", "Manager", "StoreKeeper"))):
    try:
        pid = db.add_product(body.model_dump(), opening=body.opening,
                             branch_id=body.branch_id, user_id=user["id"])
        return {"id": pid}
    except Exception as e: raise HTTPException(400, "Invalid request - check the data and try again")

@app.get("/api/stock/{branch_id}")
def stock(branch_id: int, search: str = "", user=Depends(current_user)):
    return db.branch_inventory(branch_id, search)

@app.get("/api/ledger")
def ledger(user=Depends(current_user)): return db.ledger()

def _own_branch(user, branch_id):
    if user["role"] in ("Cashier", "StoreKeeper") and user.get("branch_id") != branch_id:
        raise HTTPException(403, "You can only work on your own branch")

@app.post("/api/purchase")
def purchase(body: PurchaseIn, user=Depends(require("Admin", "Manager", "StoreKeeper"))):
    _own_branch(user, body.branch_id)
    pid = db.purchase(body.branch_id, body.supplier_id, [i.model_dump() for i in body.items],
                      body.paid, user["id"], body.bill_no)
    return {"id": pid}

@app.post("/api/transfer")
def transfer(body: TransferIn, user=Depends(require("Admin", "Manager", "StoreKeeper"))):
    _own_branch(user, body.from_branch)
    try:
        return {"transfer_no": db.transfer(body.from_branch, body.to_branch,
                                           [i.model_dump() for i in body.items], user["id"])}
    except ValueError as e: raise HTTPException(400, "Invalid request - check the data and try again")

@app.post("/api/sale")
def sale(body: SaleIn, user=Depends(current_user)):
    _own_branch(user, body.branch_id)
    try:
        return db.sale(body.branch_id, [i.model_dump() for i in body.items], body.discount,
                       body.paid, body.payment_mode, user["id"], body.customer_id)
    except ValueError as e: raise HTTPException(400, "Invalid request - check the data and try again")

@app.get("/api/sales")
def sales(d1: str = "2000-01-01", d2: str = "2999-01-01", user=Depends(current_user)):
    return db.sales_report(d1, d2)

@app.get("/api/sales/{sale_id}/items")
def sale_items(sale_id: int, user=Depends(current_user)): return db.sale_items(sale_id)

@app.get("/api/reports/gst")
def gst(d1: str, d2: str, user=Depends(current_user)): return db.gst_report(d1, d2)

@app.get("/api/reports/stock-valuation")
def stock_val(user=Depends(current_user)): return db.stock_valuation()

@app.get("/api/reports/profit")
def profit(d1: str, d2: str, user=Depends(current_user)): return db.profit_report(d1, d2)

@app.get("/api/customers")
def customers(user=Depends(current_user)): return db.customers()

@app.get("/api/suppliers")
def suppliers(user=Depends(current_user)): return db.suppliers()

@app.get("/api/customers/{cid}")
def customer(cid: int, user=Depends(current_user)): return db.customer_by_id(cid)

@app.post("/api/customers")
def add_customer(body: PartyIn, user=Depends(current_user)):
    return {"id": db.add_party("customers", body.name, body.phone, body.address)}

@app.post("/api/suppliers")
def add_supplier(body: PartyIn, user=Depends(current_user)):
    return {"id": db.add_party("suppliers", body.name, body.phone, body.address)}

@app.get("/api/expenses")
def expenses(user=Depends(current_user)): return db.expenses_list()

@app.post("/api/expenses")
def add_expense(body: ExpenseIn, user=Depends(require("Admin", "Manager"))):
    return {"id": db.add_expense(body.branch_id, body.category, body.amount, body.note, user["id"])}

@app.get("/api/users")
def users(user=Depends(require("Admin"))): return db.users_list()

@app.post("/api/users")
def add_user(body: UserIn, user=Depends(require("Admin"))):
    if body.role not in ("Admin", "Manager", "Cashier", "StoreKeeper"):
        raise HTTPException(400, "Invalid role")
    if len(body.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    try:
        return {"id": db.add_user(body.name, body.username, body.password, body.role, body.branch_id)}
    except Exception as e: raise HTTPException(400, "Invalid request - check the data and try again")

@app.get("/api/settings")
def settings(user=Depends(current_user)):
    return {r["key"]: r["value"] for r in db.q("SELECT * FROM settings")}

@app.post("/api/settings")
def set_setting(body: SettingIn, user=Depends(require("Admin"))):
    db.set_setting(body.key, body.value); return {"ok": True}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))

@app.get("/api/organization")
def get_organization(user=Depends(current_user)):
    return db.get_organization()

@app.put("/api/organization")
def save_organization(body: OrganizationIn, user=Depends(require("Admin"))):
    if body.logo and len(body.logo) > 700_000:
        raise HTTPException(400, "Logo too large (max ~500KB image)")
    return db.save_organization(body.model_dump())

@app.post("/api/change-password")
def change_password(body: ChangePasswordIn, user=Depends(current_user)):
    try:
        db.change_password(user["id"], body.current, body.new)
        return {"ok": True}
    except ValueError as e:
        raise HTTPException(400, str(e))

@app.put("/api/products/{pid}")
def update_product(pid: int, body: ProductIn, user=Depends(require("Admin", "Manager", "StoreKeeper"))):
    try: return {"id": db.update_product(pid, body.model_dump())}
    except Exception: raise HTTPException(400, "Invalid request - check the data and try again")

@app.delete("/api/products/{pid}")
def delete_product(pid: int, user=Depends(require("Admin"))):
    db.delete_product(pid); return {"ok": True}

@app.post("/api/stock/adjust")
def adjust_stock(body: AdjustIn, user=Depends(require("Admin", "Manager", "StoreKeeper"))):
    _own_branch(user, body.branch_id)
    return {"balance": db.adjust_stock(body.product_id, body.branch_id, body.new_qty, user["id"], body.reason)}

@app.post("/api/customers/{cid}/payment")
def customer_payment(cid: int, body: PaymentIn, user=Depends(current_user)):
    return db.record_payment("customers", cid, body.amount)

@app.post("/api/suppliers/{sid}/payment")
def supplier_payment(sid: int, body: PaymentIn, user=Depends(require("Admin", "Manager"))):
    return db.record_payment("suppliers", sid, body.amount)

@app.get("/api/sales/{sale_id}")
def sale_by_id(sale_id: int, user=Depends(current_user)):
    s = db.sale_by_id(sale_id)
    if not s: raise HTTPException(404, "Sale not found")
    return s
