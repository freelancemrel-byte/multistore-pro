"""MultiStore Pro - database layer (SQLite, production-ready).
Tables: branches, users, categories, products, branch_stock, stock_ledger,
customers, suppliers, sales, sale_items, purchases, purchase_items,
transfers, transfer_items, expenses, settings.
All stock changes go through the ledger inside transactions."""
import sqlite3, hashlib, os, secrets, datetime, threading

DB_PATH = os.environ.get("MULTISTORE_DB", os.path.join(os.path.dirname(__file__), "..", "data", "multistore.db"))

def now(): return datetime.datetime.now().isoformat(timespec="seconds")
def today(): return datetime.date.today().isoformat()

def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(8)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 100_000).hex()

def check_pw(pw, stored):
    try:
        salt, _ = stored.split("$", 1)
        return secrets.compare_digest(hash_pw(pw, salt), stored)
    except Exception:
        return False

class DB:
    def __init__(self, path=None):
        self.path = path or DB_PATH
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self._lock = threading.RLock()
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.migrate()
        self.seed()

    def migrate(self):
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS branches(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
          type TEXT NOT NULL CHECK(type IN('Store','Shop','Office')), address TEXT DEFAULT '',
          phone TEXT DEFAULT '', gstin TEXT DEFAULT '', active INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
          username TEXT UNIQUE NOT NULL, password TEXT NOT NULL,
          role TEXT NOT NULL CHECK(role IN('Admin','Manager','Cashier','StoreKeeper')),
          branch_id INTEGER REFERENCES branches(id), active INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
          sku TEXT UNIQUE NOT NULL, barcode TEXT UNIQUE NOT NULL, category TEXT DEFAULT '',
          unit TEXT DEFAULT 'pcs', hsn TEXT DEFAULT '', gst_rate REAL DEFAULT 0,
          purchase_price REAL DEFAULT 0, sale_price REAL DEFAULT 0, mrp REAL DEFAULT 0,
          min_stock REAL DEFAULT 5, active INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS branch_stock(product_id INTEGER, branch_id INTEGER,
          qty REAL DEFAULT 0, PRIMARY KEY(product_id, branch_id));
        CREATE TABLE IF NOT EXISTS stock_ledger(id INTEGER PRIMARY KEY, ts TEXT, product_id INTEGER,
          branch_id INTEGER, change REAL, balance REAL, reason TEXT, ref TEXT, user_id INTEGER);
        CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
          phone TEXT DEFAULT '', address TEXT DEFAULT '', balance REAL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS suppliers(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
          phone TEXT DEFAULT '', address TEXT DEFAULT '', gstin TEXT DEFAULT '', balance REAL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS sales(id INTEGER PRIMARY KEY, invoice_no TEXT UNIQUE, ts TEXT,
          branch_id INTEGER, customer_id INTEGER, subtotal REAL, discount REAL DEFAULT 0,
          tax REAL DEFAULT 0, total REAL, paid REAL DEFAULT 0, payment_mode TEXT DEFAULT 'Cash',
          user_id INTEGER, status TEXT DEFAULT 'Completed');
        CREATE TABLE IF NOT EXISTS sale_items(id INTEGER PRIMARY KEY, sale_id INTEGER,
          product_id INTEGER, name TEXT, qty REAL, rate REAL, gst_rate REAL, amount REAL);
        CREATE TABLE IF NOT EXISTS purchases(id INTEGER PRIMARY KEY, bill_no TEXT, ts TEXT,
          branch_id INTEGER, supplier_id INTEGER, total REAL, paid REAL DEFAULT 0, user_id INTEGER);
        CREATE TABLE IF NOT EXISTS purchase_items(id INTEGER PRIMARY KEY, purchase_id INTEGER,
          product_id INTEGER, qty REAL, rate REAL, amount REAL);
        CREATE TABLE IF NOT EXISTS transfers(id INTEGER PRIMARY KEY, transfer_no TEXT UNIQUE, ts TEXT,
          from_branch INTEGER, to_branch INTEGER, status TEXT DEFAULT 'Completed', user_id INTEGER);
        CREATE TABLE IF NOT EXISTS transfer_items(id INTEGER PRIMARY KEY, transfer_id INTEGER,
          product_id INTEGER, qty REAL);
        CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY, ts TEXT, branch_id INTEGER,
          category TEXT, amount REAL, note TEXT, user_id INTEGER);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
        """)
        self.conn.commit()

    def seed(self):
        c = self.conn
        if c.execute("SELECT COUNT(*) FROM branches").fetchone()[0] == 0:
            c.executemany("INSERT INTO branches(name,type,address,phone) VALUES(?,?,?,?)", [
                ("Main Store - Warehouse", "Store", "Industrial Area", ""),
                ("City Shop - Counter 1", "Shop", "Main Market", ""),
                ("Head Office", "Office", "Main Market, 1st Floor", "")])
            c.executemany("INSERT INTO users(name,username,password,role,branch_id) VALUES(?,?,?,?,?)", [
                ("Administrator", "admin", hash_pw("admin123"), "Admin", 3),
                ("Store Keeper", "store", hash_pw("store123"), "StoreKeeper", 1),
                ("Cashier", "cashier", hash_pw("cashier123"), "Cashier", 2)])
            for cat in ["Grocery", "Electronics", "Clothing", "Household", "General"]:
                c.execute("INSERT OR IGNORE INTO categories(name) VALUES(?)", (cat,))
            demo = [("Basmati Rice 5kg", "RICE5", "8901001000011", "Grocery", "pcs", "1006", 5, 520, 649, 699),
                    ("Atta 10kg", "ATTA10", "8901001000028", "Grocery", "pcs", "1101", 5, 380, 450, 499),
                    ("Sunflower Oil 1L", "OIL1", "8901001000035", "Grocery", "pcs", "1512", 5, 120, 145, 160),
                    ("Wireless Earbuds", "EARBUD", "8901001000042", "Electronics", "pcs", "8518", 18, 800, 1299, 1999),
                    ("Cotton T-Shirt", "TSHIRT", "8901001000059", "Clothing", "pcs", "6109", 12, 250, 499, 799)]
            for name, sku, bc, cat, unit, hsn, gst, pp, sp, mrp in demo:
                cur = c.execute("INSERT INTO products(name,sku,barcode,category,unit,hsn,gst_rate,purchase_price,sale_price,mrp) VALUES(?,?,?,?,?,?,?,?,?,?)",
                                (name, sku, bc, cat, unit, hsn, gst, pp, sp, mrp))
                pid = cur.lastrowid
                self._stock(pid, 1, 100, "Opening stock", "SEED", 1, commit=False)
                self._stock(pid, 2, 25, "Opening stock", "SEED", 1, commit=False)
            for k, v in [("company_name", "MultiStore Pro"), ("company_address", "Main Market"),
                         ("company_phone", ""), ("company_gstin", ""), ("currency", "Rs."),
                         ("invoice_footer", "Thank you for shopping with us!"),
                         ("label_width_mm", "50"), ("label_height_mm", "30"),
                         ("label_show_price", "1"), ("label_show_mrp", "1"), ("label_show_name", "1")]:
                c.execute("INSERT OR IGNORE INTO settings VALUES(?,?)", (k, v))
            c.commit()

    # ---------- helpers ----------
    def q(self, sql, args=()): return [dict(r) for r in self.conn.execute(sql, args).fetchall()]
    def one(self, sql, args=()):
        r = self.conn.execute(sql, args).fetchone()
        return dict(r) if r else None
    def setting(self, key, default=""):
        r = self.one("SELECT value FROM settings WHERE key=?", (key,))
        return r["value"] if r else default
    def set_setting(self, key, value):
        self.conn.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=?", (key, value, value))
        self.conn.commit()

    def login(self, username, password):
        u = self.one("SELECT * FROM users WHERE username=? AND active=1", (username.strip(),))
        if u and check_pw(password, u["password"]):
            u.pop("password"); return u
        return None

    def _stock(self, pid, branch, change, reason, ref, user_id, commit=True):
        row = self.one("SELECT qty FROM branch_stock WHERE product_id=? AND branch_id=?", (pid, branch))
        bal = (row["qty"] if row else 0) + change
        if bal < -0.0001:
            raise ValueError("Insufficient stock")
        self.conn.execute("INSERT INTO branch_stock VALUES(?,?,?) ON CONFLICT(product_id,branch_id) DO UPDATE SET qty=?",
                          (pid, branch, bal, bal))
        self.conn.execute("INSERT INTO stock_ledger(ts,product_id,branch_id,change,balance,reason,ref,user_id) VALUES(?,?,?,?,?,?,?,?)",
                          (now(), pid, branch, change, bal, reason, ref, user_id))
        if commit: self.conn.commit()
        return bal

    # ---------- products ----------
    def add_product(self, d, opening=None, branch_id=1, user_id=1):
        cur = self.conn.execute(
            "INSERT INTO products(name,sku,barcode,category,unit,hsn,gst_rate,purchase_price,sale_price,mrp,min_stock) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (d["name"], d["sku"], d["barcode"], d.get("category",""), d.get("unit","pcs"), d.get("hsn",""),
             d.get("gst_rate",0), d.get("purchase_price",0), d.get("sale_price",0), d.get("mrp",0), d.get("min_stock",5)))
        pid = cur.lastrowid
        if opening:
            self._stock(pid, branch_id, opening, "Opening stock", "NEW", user_id, commit=False)
        self.conn.commit(); return pid

    def products(self, search=""):
        s = f"%{search}%"
        return self.q("""SELECT p.*, COALESCE((SELECT SUM(qty) FROM branch_stock WHERE product_id=p.id),0) total_stock
            FROM products p WHERE p.active=1 AND (p.name LIKE ? OR p.sku LIKE ? OR p.barcode LIKE ?)
            ORDER BY p.name""", (s, s, s))

    def product_by_barcode(self, code):
        return self.one("SELECT * FROM products WHERE active=1 AND (barcode=? OR sku=?)", (code, code))

    def stock_at(self, pid, branch):
        r = self.one("SELECT qty FROM branch_stock WHERE product_id=? AND branch_id=?", (pid, branch))
        return r["qty"] if r else 0

    def branch_inventory(self, branch_id, search=""):
        s = f"%{search}%"
        return self.q("""SELECT p.*, COALESCE(bs.qty,0) qty FROM products p
            LEFT JOIN branch_stock bs ON bs.product_id=p.id AND bs.branch_id=?
            WHERE p.active=1 AND (p.name LIKE ? OR p.barcode LIKE ? OR p.sku LIKE ?) ORDER BY p.name""",
            (branch_id, s, s, s))

    # ---------- purchase / transfer / adjustment ----------
    def purchase(self, branch_id, supplier_id, items, paid, user_id, bill_no=""):
        total = sum(i["qty"] * i["rate"] for i in items)
        cur = self.conn.execute("INSERT INTO purchases(bill_no,ts,branch_id,supplier_id,total,paid,user_id) VALUES(?,?,?,?,?,?,?)",
                                (bill_no, now(), branch_id, supplier_id, total, paid, user_id))
        pid = cur.lastrowid
        for i in items:
            self.conn.execute("INSERT INTO purchase_items(purchase_id,product_id,qty,rate,amount) VALUES(?,?,?,?,?)",
                              (pid, i["product_id"], i["qty"], i["rate"], i["qty"]*i["rate"]))
            self._stock(i["product_id"], branch_id, i["qty"], "Purchase", f"PUR-{pid}", user_id, commit=False)
        if supplier_id:
            self.conn.execute("UPDATE suppliers SET balance=balance+? WHERE id=?", (total-paid, supplier_id))
        self.conn.commit(); return pid

    def transfer(self, from_b, to_b, items, user_id):
        if from_b == to_b: raise ValueError("From and To branch cannot be same")
        no = "TRF-" + datetime.datetime.now().strftime("%Y%m%d%H%M%S") + "-" + secrets.token_hex(2).upper()
        cur = self.conn.execute("INSERT INTO transfers(transfer_no,ts,from_branch,to_branch,user_id) VALUES(?,?,?,?,?)",
                                (no, now(), from_b, to_b, user_id))
        tid = cur.lastrowid
        try:
            for i in items:
                self.conn.execute("INSERT INTO transfer_items(transfer_id,product_id,qty) VALUES(?,?,?)",
                                  (tid, i["product_id"], i["qty"]))
                self._stock(i["product_id"], from_b, -i["qty"], "Transfer out", no, user_id, commit=False)
                self._stock(i["product_id"], to_b, i["qty"], "Transfer in", no, user_id, commit=False)
        except Exception:
            self.conn.rollback(); raise
        self.conn.commit(); return no

    def adjust_stock(self, pid, branch, new_qty, user_id, reason="Manual adjustment"):
        cur_qty = self.stock_at(pid, branch)
        return self._stock(pid, branch, new_qty - cur_qty, reason, "ADJ", user_id)

    # ---------- sale (POS) ----------
    def sale(self, branch_id, items, discount, paid, payment_mode, user_id, customer_id=None):
        subtotal = sum(i["qty"] * i["rate"] for i in items)
        tax = sum(i["qty"] * i["rate"] * i.get("gst_rate",0) / (100 + i.get("gst_rate",0)) for i in items)
        total = round(subtotal - discount, 2)
        no = "INV-" + datetime.datetime.now().strftime("%Y%m%d%H%M%S") + "-" + secrets.token_hex(2).upper()
        cur = self.conn.execute(
            "INSERT INTO sales(invoice_no,ts,branch_id,customer_id,subtotal,discount,tax,total,paid,payment_mode,user_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (no, now(), branch_id, customer_id, subtotal, discount, round(tax,2), total, paid, payment_mode, user_id))
        sid = cur.lastrowid
        try:
            for i in items:
                self.conn.execute("INSERT INTO sale_items(sale_id,product_id,name,qty,rate,gst_rate,amount) VALUES(?,?,?,?,?,?,?)",
                                  (sid, i["product_id"], i["name"], i["qty"], i["rate"], i.get("gst_rate",0), i["qty"]*i["rate"]))
                self._stock(i["product_id"], branch_id, -i["qty"], "Sale", no, user_id, commit=False)
        except Exception:
            self.conn.rollback(); raise
        if customer_id and paid < total:
            self.conn.execute("UPDATE customers SET balance=balance+? WHERE id=?", (total-paid, customer_id))
        self.conn.commit()
        return self.one("SELECT * FROM sales WHERE id=?", (sid,))

    # ---------- reports ----------
    def dashboard(self):
        d = today()
        return {
            "today_sales": self.one("SELECT COALESCE(SUM(total),0) v, COUNT(*) c FROM sales WHERE date(ts)=?", (d,)),
            "today_purchases": self.one("SELECT COALESCE(SUM(total),0) v FROM purchases WHERE date(ts)=?", (d,)),
            "products": self.one("SELECT COUNT(*) c FROM products WHERE active=1")["c"],
            "stock_value": self.one("""SELECT COALESCE(SUM(bs.qty*p.purchase_price),0) v
                FROM branch_stock bs JOIN products p ON p.id=bs.product_id""")["v"],
            "low_stock": self.q("""SELECT p.name, b.name branch, bs.qty, p.min_stock FROM branch_stock bs
                JOIN products p ON p.id=bs.product_id JOIN branches b ON b.id=bs.branch_id
                WHERE bs.qty<=p.min_stock ORDER BY bs.qty LIMIT 20"""),
            "branch_sales": self.q("""SELECT b.name, COALESCE(SUM(s.total),0) total, COUNT(s.id) bills
                FROM branches b LEFT JOIN sales s ON s.branch_id=b.id AND date(s.ts)=?
                GROUP BY b.id""", (d,)),
            "top_products": self.q("""SELECT name, SUM(qty) qty, SUM(amount) amount FROM sale_items
                GROUP BY name ORDER BY qty DESC LIMIT 10"""),
            "customer_dues": self.one("SELECT COALESCE(SUM(balance),0) v FROM customers WHERE balance>0")["v"],
            "supplier_dues": self.one("SELECT COALESCE(SUM(balance),0) v FROM suppliers WHERE balance>0")["v"],
        }

    def sales_report(self, d1, d2, branch_id=None):
        sql = """SELECT s.*, b.name branch, COALESCE(c.name,'Walk-in') customer FROM sales s
                 JOIN branches b ON b.id=s.branch_id LEFT JOIN customers c ON c.id=s.customer_id
                 WHERE date(s.ts) BETWEEN ? AND ?"""
        args = [d1, d2]
        if branch_id: sql += " AND s.branch_id=?"; args.append(branch_id)
        return self.q(sql + " ORDER BY s.ts DESC", args)

    def gst_report(self, d1, d2):
        return self.q("""SELECT si.gst_rate, SUM(si.amount) taxable_incl,
            SUM(si.amount*si.gst_rate/(100+si.gst_rate)) tax FROM sale_items si
            JOIN sales s ON s.id=si.sale_id WHERE date(s.ts) BETWEEN ? AND ?
            GROUP BY si.gst_rate ORDER BY si.gst_rate""", (d1, d2))

    def backup(self, dest):
        import shutil; self.conn.commit(); shutil.copy(self.path, dest)

    # ---------- API-friendly accessors (used by desktop + online backend) ----------
    def branches_list(self): return self.q("SELECT * FROM branches WHERE active=1 ORDER BY id")
    def branch_by_id(self, bid): return self.one("SELECT * FROM branches WHERE id=?", (bid,))
    def customers(self): return self.q("SELECT * FROM customers ORDER BY name")
    def suppliers(self): return self.q("SELECT * FROM suppliers ORDER BY name")
    def customer_by_id(self, cid): return self.one("SELECT * FROM customers WHERE id=?", (cid,))
    def sale_items(self, sale_id): return self.q("SELECT * FROM sale_items WHERE sale_id=?", (sale_id,))
    def ledger(self, limit=200):
        return self.q("""SELECT l.ts, p.name, b.name branch, l.change, l.balance, l.reason, l.ref
            FROM stock_ledger l JOIN products p ON p.id=l.product_id JOIN branches b ON b.id=l.branch_id
            ORDER BY l.id DESC LIMIT ?""", (limit,))
    def stock_valuation(self):
        return self.q("""SELECT p.name, b.name branch, bs.qty, p.purchase_price, bs.qty*p.purchase_price value
            FROM branch_stock bs JOIN products p ON p.id=bs.product_id JOIN branches b ON b.id=bs.branch_id
            ORDER BY b.name, p.name""")
    def profit_report(self, d1, d2):
        return self.q("""SELECT date(s.ts) day, SUM(s.total) sales, SUM(si.qty*p.purchase_price) cost
            FROM sales s JOIN sale_items si ON si.sale_id=s.id JOIN products p ON p.id=si.product_id
            WHERE date(s.ts) BETWEEN ? AND ? GROUP BY day ORDER BY day""", (d1, d2))
    def add_party(self, table, name, phone, address):
        assert table in ("customers", "suppliers")
        cur = self.conn.execute(f"INSERT INTO {table}(name,phone,address) VALUES(?,?,?)", (name, phone, address))
        self.conn.commit(); return cur.lastrowid
    def add_expense(self, branch_id, category, amount, note, user_id):
        cur = self.conn.execute("INSERT INTO expenses(ts,branch_id,category,amount,note,user_id) VALUES(?,?,?,?,?,?)",
                                (now(), branch_id, category, amount, note, user_id))
        self.conn.commit(); return cur.lastrowid
    def expenses_list(self):
        return self.q("""SELECT e.ts, b.name branch, e.category, e.amount, e.note FROM expenses e
            JOIN branches b ON b.id=e.branch_id ORDER BY e.id DESC LIMIT 100""")
    def add_branch(self, name, type_, address):
        cur = self.conn.execute("INSERT INTO branches(name,type,address) VALUES(?,?,?)", (name, type_, address))
        self.conn.commit(); return cur.lastrowid
    def add_user(self, name, username, password, role, branch_id):
        cur = self.conn.execute("INSERT INTO users(name,username,password,role,branch_id) VALUES(?,?,?,?,?)",
                                (name, username, hash_pw(password), role, branch_id))
        self.conn.commit(); return cur.lastrowid
    def users_list(self):
        return self.q("SELECT u.id,u.name,u.username,u.role,u.branch_id,b.name branch FROM users u LEFT JOIN branches b ON b.id=u.branch_id")

    # ---------- organization profile ----------
    ORG_FIELDS = ["name","tagline","logo","address","city","state","country","pincode",
                  "phone","email","website","gstin","pan","license","bank_details",
                  "currency","invoice_footer","brand_color"]
    def get_organization(self):
        org = {f: self.setting("org_" + f, "") for f in self.ORG_FIELDS}
        # fall back to legacy company_* settings
        org["name"] = org["name"] or self.setting("company_name", "MultiStore Pro")
        org["address"] = org["address"] or self.setting("company_address", "")
        org["phone"] = org["phone"] or self.setting("company_phone", "")
        org["gstin"] = org["gstin"] or self.setting("company_gstin", "")
        org["currency"] = org["currency"] or self.setting("currency", "Rs.")
        org["invoice_footer"] = org["invoice_footer"] or self.setting("invoice_footer", "Thank you!")
        return org
    def save_organization(self, org):
        for f in self.ORG_FIELDS:
            if f in org and org[f] is not None:
                self.set_setting("org_" + f, str(org[f]))
        # keep legacy keys in sync so invoices/labels/reports pick it up
        self.set_setting("company_name", org.get("name", ""))
        self.set_setting("company_address", ", ".join(x for x in [org.get("address",""), org.get("city",""), org.get("state",""), org.get("pincode","")] if x))
        self.set_setting("company_phone", org.get("phone", ""))
        self.set_setting("company_gstin", org.get("gstin", ""))
        if org.get("currency"): self.set_setting("currency", org["currency"])
        if org.get("invoice_footer"): self.set_setting("invoice_footer", org["invoice_footer"])
        return self.get_organization()

    def change_password(self, user_id, current, new):
        u = self.one("SELECT * FROM users WHERE id=?", (user_id,))
        if not u or not check_pw(current, u["password"]):
            raise ValueError("Current password is wrong")
        if len(new) < 8:
            raise ValueError("New password must be at least 8 characters")
        self.conn.execute("UPDATE users SET password=? WHERE id=?", (hash_pw(new), user_id))
        self.conn.commit(); return True

    # ---------- complete feature set ----------
    def update_product(self, pid, d):
        self.conn.execute("""UPDATE products SET name=?,sku=?,barcode=?,category=?,unit=?,hsn=?,
            gst_rate=?,purchase_price=?,sale_price=?,mrp=?,min_stock=? WHERE id=?""",
            (d["name"], d["sku"], d["barcode"], d.get("category",""), d.get("unit","pcs"),
             d.get("hsn",""), d.get("gst_rate",0), d.get("purchase_price",0),
             d.get("sale_price",0), d.get("mrp",0), d.get("min_stock",5), pid))
        self.conn.commit(); return pid
    def delete_product(self, pid):
        self.conn.execute("UPDATE products SET active=0 WHERE id=?", (pid,))
        self.conn.commit(); return True
    def record_payment(self, table, party_id, amount):
        assert table in ("customers", "suppliers")
        self.conn.execute(f"UPDATE {table} SET balance=balance-? WHERE id=?", (amount, party_id))
        self.conn.commit()
        return self.one(f"SELECT * FROM {table} WHERE id=?", (party_id,))
    def sale_by_id(self, sale_id):
        return self.one("SELECT * FROM sales WHERE id=?", (sale_id,))
