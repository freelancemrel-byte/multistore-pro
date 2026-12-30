"""MultiStore Pro - Windows desktop application (CustomTkinter).
Three work areas in one app:
  1. STORE  - multi-branch retail inventory (products, purchase, transfer, stock)
  2. SHOP   - retail POS billing with barcode scanning + invoice printing
  3. OFFICE - reports, management, users, branches, settings, label customisation
Run: python app.py   (Windows: double-click run.bat / build .exe with build_exe.bat)
"""
import customtkinter as ctk
from tkinter import ttk, messagebox, filedialog
import datetime, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core.db import DB, today, hash_pw
from core import printing
import json as _json
_config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
API_URL = os.environ.get("MULTISTORE_API_URL", "")
if not API_URL and os.path.exists(_config_path):
    API_URL = _json.load(open(_config_path)).get("api_url", "")

import json as _prefs_json
_prefs_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_settings.json")
PREFS = {}
if os.path.exists(_prefs_path):
    try: PREFS = _prefs_json.load(open(_prefs_path))
    except Exception: PREFS = {}
def save_prefs():
    _prefs_json.dump(PREFS, open(_prefs_path, "w"), indent=2)
ctk.set_appearance_mode(PREFS.get("appearance", "dark"))
ctk.set_default_color_theme(PREFS.get("theme", "blue"))
if API_URL:
    from core.api_client import ApiClient
    db = ApiClient(API_URL)   # ONLINE mode: Store/Shop/Office sab ek server se jude
else:
    db = DB()                 # OFFLINE mode: local SQLite
USER = None

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("MultiStore Pro")
        self.geometry("1280x800")
        self.minsize(1024, 640)
        self._last_activity = __import__("time").time()
        for ev in ("<Key>", "<Button>", "<Motion>"):
            self.bind_all(ev, lambda e: setattr(self, "_last_activity", __import__("time").time()))
        self.after(30000, self._check_idle)
        self.show_login()

    def _check_idle(self):
        # 15 minute idle = auto logout (counter par khula PC surakshit rahe)
        import time
        if USER and time.time() - self._last_activity > int(PREFS.get("idle_minutes", 15)) * 60:
            messagebox.showinfo("Session locked", "Auto-logged out after 15 minutes idle. Please log in again.")
            self.show_login()
        self.after(30000, self._check_idle)

    def clear(self):
        for w in self.winfo_children(): w.destroy()

    # ---------------- login ----------------
    def show_login(self):
        self.clear()
        f = ctk.CTkFrame(self, width=420, corner_radius=16)
        f.place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(f, text="🏬 MultiStore Pro", font=("Arial", 28, "bold")).pack(pady=(28, 4))
        ctk.CTkLabel(f, text="Store  •  Shop  •  Office", text_color="gray").pack(pady=(0, 18))
        self.u = ctk.CTkEntry(f, placeholder_text="Username", width=300, height=42); self.u.pack(pady=6)
        self.p = ctk.CTkEntry(f, placeholder_text="Password", show="•", width=300, height=42); self.p.pack(pady=6)
        self.p.bind("<Return>", lambda e: self.do_login())
        ctk.CTkButton(f, text="Login", width=300, height=44, command=self.do_login).pack(pady=(14, 6))
        ctk.CTkLabel(f, text="Demo: admin/admin123 • store/store123 • cashier/cashier123",
                     text_color="gray", font=("Arial", 11)).pack(pady=(0, 24))

    def do_login(self):
        global USER
        USER = db.login(self.u.get(), self.p.get())
        if not USER:
            messagebox.showerror("Login failed", "Wrong username or password"); return
        if self.p.get() in ("admin123", "store123", "cashier123"):
            messagebox.showwarning("Default password!",
                "You are using a demo password. Change it now from Settings > Change Password.")
        self.show_home()

    # ---------------- shell ----------------
    def show_home(self):
        self.clear()
        side = ctk.CTkFrame(self, width=230, corner_radius=0)
        side.pack(side="left", fill="y"); side.pack_propagate(False)
        ctk.CTkLabel(side, text="🏬 MultiStore Pro", font=("Arial", 19, "bold")).pack(pady=(18, 2))
        ctk.CTkLabel(side, text=f"{USER['name']} ({USER['role']})", text_color="gray",
                     font=("Arial", 12)).pack(pady=(0, 16))
        self.main = ctk.CTkScrollableFrame(self, corner_radius=0)
        self.main.pack(side="right", fill="both", expand=True)
        menus = [
            ("🏠 Dashboard", self.page_dashboard),
            ("🏭 STORE — Inventory", None),
            ("   Products", self.page_products),
            ("   Branch Stock", self.page_branch_stock),
            ("   Purchase Entry", self.page_purchase),
            ("   Branch Transfer", self.page_transfer),
            ("   Stock Ledger", self.page_ledger),
            ("🛒 SHOP — POS Billing", self.page_pos),
            ("   Sales History", self.page_sales),
            ("🏢 OFFICE — Management", None),
            ("   Reports", self.page_reports),
            ("   Customers & Suppliers", self.page_parties),
            ("   Expenses", self.page_expenses),
            ("   Branches & Users", self.page_admin),
            ("🏷️ Barcode & Labels", self.page_labels),
            ("🏢 Organization Details", self.page_organization),
            ("⚙️ Settings", self.page_settings),
        ]
        for label, fn in menus:
            if fn is None:
                ctk.CTkLabel(side, text=label, font=("Arial", 13, "bold"),
                             text_color="#4da3ff").pack(anchor="w", padx=16, pady=(14, 4))
            else:
                ctk.CTkButton(side, text=label, anchor="w", fg_color="transparent",
                              hover_color="#2b2b2b", command=fn).pack(fill="x", padx=8, pady=1)
        ctk.CTkButton(side, text="Logout", fg_color="#8b2020", command=self.show_login).pack(
            side="bottom", fill="x", padx=12, pady=14)
        self.page_dashboard()

    def page(self, title):
        for w in self.main.winfo_children(): w.destroy()
        ctk.CTkLabel(self.main, text=title, font=("Arial", 24, "bold")).pack(anchor="w", padx=20, pady=(16, 10))

    def table(self, headers, rows, height=14):
        t = ttk.Treeview(self.main, columns=headers, show="headings", height=height)
        for h in headers:
            t.heading(h, text=h); t.column(h, width=max(90, 900 // len(headers)))
        for r in rows: t.insert("", "end", values=r)
        t.pack(fill="x", padx=20, pady=8)
        return t

    def row(self):
        f = ctk.CTkFrame(self.main, fg_color="transparent"); f.pack(fill="x", padx=20, pady=4); return f

    def entry(self, parent, ph, w=170):
        e = ctk.CTkEntry(parent, placeholder_text=ph, width=w); e.pack(side="left", padx=4); return e

    def branches(self, types=None):
        rows = db.branches_list()
        return [b for b in rows if not types or b["type"] in types]

    def branch_picker(self, parent, types=None):
        bs = self.branches(types)
        m = {f"{b['name']} ({b['type']})": b["id"] for b in bs}
        cb = ctk.CTkComboBox(parent, values=list(m.keys()) or ["-"], width=260)
        if m: cb.set(next(iter(m)))
        cb.pack(side="left", padx=4)
        return cb, m

    # ---------------- dashboard ----------------
    def page_dashboard(self):
        self.page("🏠 Dashboard — Today")
        d = db.dashboard(); cur = db.setting("currency", "Rs.")
        cards = [("Today's Sales", f"{cur} {d['today_sales']['v']:.2f}  ({d['today_sales']['c']} bills)"),
                 ("Today's Purchases", f"{cur} {d['today_purchases']['v']:.2f}"),
                 ("Products", str(d["products"])),
                 ("Stock Value (cost)", f"{cur} {d['stock_value']:.2f}"),
                 ("Customer Dues", f"{cur} {d['customer_dues']:.2f}"),
                 ("Supplier Dues", f"{cur} {d['supplier_dues']:.2f}")]
        f = self.row()
        for i, (k, v) in enumerate(cards):
            c = ctk.CTkFrame(f, corner_radius=12)
            c.grid(row=i // 3, column=i % 3, padx=6, pady=6, sticky="ew")
            f.grid_columnconfigure(i % 3, weight=1)
            ctk.CTkLabel(c, text=k, text_color="gray").pack(pady=(10, 0))
            ctk.CTkLabel(c, text=v, font=("Arial", 19, "bold")).pack(pady=(0, 12))
        ctk.CTkLabel(self.main, text="Branch-wise sales today", font=("Arial", 16, "bold")).pack(anchor="w", padx=20, pady=(14, 0))
        self.table(["Branch", "Bills", "Sales"], [(b["name"], b["bills"], f"{b['total']:.2f}") for b in d["branch_sales"]], 5)
        ctk.CTkLabel(self.main, text="⚠️ Low stock alerts", font=("Arial", 16, "bold")).pack(anchor="w", padx=20, pady=(10, 0))
        self.table(["Product", "Branch", "Stock", "Min"], [(x["name"], x["branch"], x["qty"], x["min_stock"]) for x in d["low_stock"]], 8)

    # ---------------- STORE ----------------
    def page_products(self):
        self.page("🏭 Products (Store master)")
        f = self.row()
        self.p_name = self.entry(f, "Product name*", 210); self.p_sku = self.entry(f, "SKU*", 110)
        self.p_bc = self.entry(f, "Barcode (blank = auto)", 170)
        ctk.CTkButton(f, text="Generate Barcode", width=140,
                      command=lambda: (self.p_bc.delete(0, "end"), self.p_bc.insert(0, printing.generate_barcode()))).pack(side="left", padx=4)
        f2 = self.row()
        self.p_cat = self.entry(f2, "Category", 130); self.p_unit = self.entry(f2, "Unit (pcs/kg)", 110)
        self.p_hsn = self.entry(f2, "HSN", 80); self.p_gst = self.entry(f2, "GST %", 70)
        self.p_pp = self.entry(f2, "Purchase price", 120); self.p_sp = self.entry(f2, "Sale price", 110)
        self.p_mrp = self.entry(f2, "MRP", 90); self.p_open = self.entry(f2, "Opening stock", 110)
        ctk.CTkButton(self.row(), text="➕ Add Product", command=self.add_product).pack(side="left", padx=4)
        f3 = self.row(); self.p_search = self.entry(f3, "Search name / SKU / barcode", 300)
        ctk.CTkButton(f3, text="Search", command=self.page_products_refresh).pack(side="left", padx=4)
        self.p_table_holder = ctk.CTkFrame(self.main, fg_color="transparent"); self.p_table_holder.pack(fill="x")
        self.page_products_refresh()

    def page_products_refresh(self):
        for w in self.p_table_holder.winfo_children(): w.destroy()
        rows = db.products(self.p_search.get() if hasattr(self, "p_search") else "")
        t = ttk.Treeview(self.p_table_holder, columns=["Name","SKU","Barcode","Category","GST%","Buy","Sell","MRP","Stock"],
                         show="headings", height=16)
        for h in t["columns"]: t.heading(h, text=h); t.column(h, width=110)
        self._product_rows = {str(p["id"]): p for p in rows}
        for p in rows:
            t.insert("", "end", iid=str(p["id"]), values=(p["name"], p["sku"], p["barcode"], p["category"], p["gst_rate"],
                     p["purchase_price"], p["sale_price"], p["mrp"], p["total_stock"]))
        t.pack(fill="x", padx=20, pady=8)
        self._product_table = t
        f = ctk.CTkFrame(self.p_table_holder, fg_color="transparent"); f.pack(fill="x", padx=20)
        def selected():
            sel = t.selection()
            return self._product_rows.get(sel[0]) if sel else None
        def edit():
            p = selected()
            if not p: messagebox.showerror("Select", "Please select a product first"); return
            self.p_name.delete(0,"end"); self.p_name.insert(0,p["name"])
            self.p_sku.delete(0,"end"); self.p_sku.insert(0,p["sku"])
            self.p_bc.delete(0,"end"); self.p_bc.insert(0,p["barcode"])
            self.p_cat.delete(0,"end"); self.p_cat.insert(0,p["category"])
            self.p_gst.delete(0,"end"); self.p_gst.insert(0,str(p["gst_rate"]))
            self.p_pp.delete(0,"end"); self.p_pp.insert(0,str(p["purchase_price"]))
            self.p_sp.delete(0,"end"); self.p_sp.insert(0,str(p["sale_price"]))
            self.p_mrp.delete(0,"end"); self.p_mrp.insert(0,str(p["mrp"]))
            self._editing_product = p["id"]
            messagebox.showinfo("Edit mode", "Edit the details in the form above and press 'Add Product' to update.")
        def delete():
            p = selected()
            if not p: messagebox.showerror("Select", "Please select a product first"); return
            if messagebox.askyesno("Delete", f"{p['name']} delete this product?"):
                try: db.delete_product(p["id"]); self.page_products()
                except Exception as e: messagebox.showerror("Error", str(e))
        ctk.CTkButton(f, text="✏️ Edit Selected", command=edit).pack(side="left", padx=4)
        ctk.CTkButton(f, text="🗑️ Delete Selected", fg_color="#8b2020", command=delete).pack(side="left", padx=4)

    def add_product(self):
        try:
            bc = self.p_bc.get().strip() or printing.generate_barcode()
            if getattr(self, "_editing_product", None):
                db.update_product(self._editing_product,
                    {"name": self.p_name.get().strip(), "sku": self.p_sku.get().strip(), "barcode": bc,
                     "category": self.p_cat.get(), "unit": self.p_unit.get() or "pcs", "hsn": self.p_hsn.get(),
                     "gst_rate": float(self.p_gst.get() or 0), "purchase_price": float(self.p_pp.get() or 0),
                     "sale_price": float(self.p_sp.get() or 0), "mrp": float(self.p_mrp.get() or 0)})
                self._editing_product = None
                messagebox.showinfo("Updated", "Product updated.")
                self.page_products(); return
            db.add_product({"name": self.p_name.get().strip(), "sku": self.p_sku.get().strip() or bc[-6:],
                "barcode": bc, "category": self.p_cat.get(), "unit": self.p_unit.get() or "pcs",
                "hsn": self.p_hsn.get(), "gst_rate": float(self.p_gst.get() or 0),
                "purchase_price": float(self.p_pp.get() or 0), "sale_price": float(self.p_sp.get() or 0),
                "mrp": float(self.p_mrp.get() or 0)},
                opening=float(self.p_open.get() or 0), branch_id=1, user_id=USER["id"])
            messagebox.showinfo("Done", f"Product added. Barcode: {bc}")
            self.page_products()
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def page_branch_stock(self):
        self.page("🏭 Branch-wise Stock")
        f = self.row(); cb, m = self.branch_picker(f)
        search = self.entry(f, "Search", 220)
        holder = ctk.CTkFrame(self.main, fg_color="transparent"); holder.pack(fill="x")
        def refresh():
            for w in holder.winfo_children(): w.destroy()
            rows = db.branch_inventory(m[cb.get()], search.get())
            t = ttk.Treeview(holder, columns=["Product","Barcode","Category","Stock","Min","Sell Price"], show="headings", height=18)
            for h in t["columns"]: t.heading(h, text=h); t.column(h, width=140)
            for p in rows:
                t.insert("", "end", values=(p["name"], p["barcode"], p["category"], p["qty"], p["min_stock"], p["sale_price"]),
                         tags=("low",) if p["qty"] <= p["min_stock"] else ())
            t.tag_configure("low", foreground="#ff6666"); t.pack(fill="x", padx=20, pady=8)
        ctk.CTkButton(f, text="Show", command=refresh).pack(side="left", padx=4)
        def print_stock():
            rows = db.branch_inventory(m[cb.get()])
            path = printing.report_pdf(db, f"Stock Report — {cb.get()}", ["Product","Barcode","Stock","Sell Price"],
                [(p["name"], p["barcode"], p["qty"], p["sale_price"]) for p in rows])
            printing.open_file(path)
        ctk.CTkButton(f, text="🖨️ Print Stock Report", command=print_stock).pack(side="left", padx=4)
        refresh()
        f2 = self.row()
        adj_code = self.entry(f2, "Adjust: barcode/SKU", 200)
        adj_qty = self.entry(f2, "New qty", 100)
        def adjust():
            p = db.product_by_barcode(adj_code.get().strip())
            if not p: messagebox.showerror("Not found", "Product not found"); return
            try:
                bal = db.adjust_stock(p["id"], m[cb.get()], float(adj_qty.get() or 0), USER["id"])
                messagebox.showinfo("Adjusted", f"{p['name']} stock is now {bal} (recorded in ledger).")
                refresh()
            except Exception as e: messagebox.showerror("Error", str(e))
        ctk.CTkButton(f2, text="⚖️ Adjust Stock", command=adjust).pack(side="left", padx=4)

    def _items_editor(self, price_field):
        """Reusable product+qty+rate line editor. Returns (frame, items_list_getter)."""
        items = []
        f = self.row()
        code = self.entry(f, "Barcode / SKU / name search", 260)
        qty = self.entry(f, "Qty", 70); qty.insert(0, "1")
        holder = ctk.CTkFrame(self.main, fg_color="transparent"); holder.pack(fill="x")
        def render():
            for w in holder.winfo_children(): w.destroy()
            t = ttk.Treeview(holder, columns=["Product","Qty","Rate","Amount"], show="headings", height=10)
            for h in t["columns"]: t.heading(h, text=h); t.column(h, width=180)
            for i in items:
                t.insert("", "end", values=(i["name"], i["qty"], i["rate"], round(i["qty"]*i["rate"],2)))
            t.pack(fill="x", padx=20, pady=6)
            total = sum(i["qty"]*i["rate"] for i in items)
            ctk.CTkLabel(holder, text=f"Total: {db.setting('currency','Rs.')} {total:.2f}",
                         font=("Arial", 16, "bold")).pack(anchor="e", padx=24)
        def add():
            p = db.product_by_barcode(code.get().strip())
            if not p:
                found = db.products(code.get().strip())
                p = found[0] if found else None
            if not p: messagebox.showerror("Not found", "Product not found"); return
            try:
                q = float(qty.get() or 1)
                if q <= 0: raise ValueError
            except ValueError:
                messagebox.showerror("Invalid qty", "Quantity must be more than 0"); return
            existing = next((i for i in items if i["product_id"] == p["id"]), None)
            if existing:
                existing["qty"] += q
            else:
                items.append({"product_id": p["id"], "name": p["name"], "qty": q,
                              "rate": p[price_field], "gst_rate": p["gst_rate"]})
            code.delete(0, "end"); qty.delete(0, "end"); qty.insert(0, "1")
            code.focus_set(); render()
        code.bind("<Return>", lambda e: add())
        ctk.CTkButton(f, text="Add Item", command=add).pack(side="left", padx=4)
        def remove_last():
            if items: items.pop(); render()
        def clear_all():
            items.clear(); render()
        ctk.CTkButton(f, text="↩ Remove Last", command=remove_last).pack(side="left", padx=4)
        ctk.CTkButton(f, text="🗑 Clear", fg_color="#8b2020", command=clear_all).pack(side="left", padx=4)
        code.focus_set()
        render()
        return items

    def page_purchase(self):
        self.page("🏭 Purchase Entry (stock in)")
        f = self.row(); ctk.CTkLabel(f, text="Branch:").pack(side="left")
        cb, m = self.branch_picker(f, ["Store", "Shop"])
        sups = db.suppliers()
        sm = {"(no supplier)": None} | {s["name"]: s["id"] for s in sups}
        scb = ctk.CTkComboBox(f, values=list(sm.keys()), width=200); scb.pack(side="left", padx=4)
        bill = self.entry(f, "Supplier bill no", 150); paid = self.entry(f, "Paid amount", 120)
        items = self._items_editor("purchase_price")
        def save():
            if not items: messagebox.showerror("Empty", "Add items first"); return
            pid = db.purchase(m[cb.get()], sm[scb.get()], items, float(paid.get() or 0), USER["id"], bill.get())
            messagebox.showinfo("Done", f"Purchase saved (#{pid}). Stock updated.")
            self.page_purchase()
        ctk.CTkButton(self.row(), text="💾 Save Purchase", height=42, command=save).pack(side="left", padx=4)

    def page_transfer(self):
        self.page("🏭 Branch Transfer (Store → Shop)")
        f = self.row(); ctk.CTkLabel(f, text="From:").pack(side="left")
        fcb, fm = self.branch_picker(f); ctk.CTkLabel(f, text="To:").pack(side="left")
        tcb, tm = self.branch_picker(f)
        if len(tm) > 1: tcb.set(list(tm.keys())[1])
        items = self._items_editor("sale_price")
        def save():
            try:
                no = db.transfer(fm[fcb.get()], tm[tcb.get()], items, USER["id"])
                messagebox.showinfo("Done", f"Transfer {no} completed. Stock moved.")
                self.page_transfer()
            except Exception as e: messagebox.showerror("Error", str(e))
        ctk.CTkButton(self.row(), text="🔁 Transfer Stock", height=42, command=save).pack(side="left", padx=4)

    def page_ledger(self):
        self.page("🏭 Stock Ledger (audit trail)")
        rows = db.ledger()
        self.table(["Time","Product","Branch","Change","Balance","Reason","Ref"],
                   [(r["ts"][:16], r["name"], r["branch"], r["change"], r["balance"], r["reason"], r["ref"]) for r in rows], 20)

    # ---------------- SHOP / POS ----------------
    def page_pos(self):
        self.page("🛒 POS Billing (Shop)")
        f = self.row(); ctk.CTkLabel(f, text="Shop branch:").pack(side="left")
        cb, m = self.branch_picker(f, ["Shop", "Store"])
        custs = db.customers()
        cm = {"Walk-in customer": None} | {f"{c['name']} {c['phone']}": c["id"] for c in custs}
        ccb = ctk.CTkComboBox(f, values=list(cm.keys()), width=220); ccb.pack(side="left", padx=4)
        items = self._items_editor("sale_price")
        f2 = self.row()
        disc = self.entry(f2, "Discount", 110); paid = self.entry(f2, "Paid amount", 130)
        mode = ctk.CTkComboBox(f2, values=["Cash", "UPI", "Card", "Credit"], width=120); mode.set(PREFS.get("default_payment", "Cash")); mode.pack(side="left", padx=4)
        def checkout():
            if not items: messagebox.showerror("Empty", "Add items first (scan barcode)"); return
            try:
                discount = float(disc.get() or 0)
                paid_amt = float(paid.get() or 0)
            except ValueError:
                messagebox.showerror("Invalid amount", "Discount and paid amount must be numbers"); return
            subtotal = sum(i["qty"]*i["rate"] for i in items)
            if discount < 0 or discount > subtotal:
                messagebox.showerror("Invalid discount", "Discount cannot be more than the bill total"); return
            total = subtotal - discount
            if mode.get() != "Credit" and paid_amt and paid_amt < total and not cm[ccb.get()]:
                messagebox.showerror("Payment short", "Paid amount is less than total. Select a customer for credit/udhaar."); return
            try:
                sale = db.sale(m[cb.get()], items, discount,
                               paid_amt or total, mode.get(), USER["id"], cm[ccb.get()])
            except Exception as e:
                messagebox.showerror("Error", str(e)); return
            branch = db.branch_by_id(m[cb.get()])
            cust = db.customer_by_id(cm[ccb.get()]) if cm[ccb.get()] else None
            sitems = db.sale_items(sale["id"])
            path = printing.invoice_pdf(db, sale, sitems, branch, cust, thermal=PREFS.get("invoice_size", "Thermal 80mm") != "A4")
            if PREFS.get("auto_print", True): printing.open_file(path)
            change = max(sale["paid"] - sale["total"], 0)
            messagebox.showinfo("Sale complete",
                f"{sale['invoice_no']}  Total {sale['total']:.2f}" +
                (f"\nChange to return: {change:.2f}" if change else "") +
                "\nInvoice opened for printing.")
            self.page_pos()
        ctk.CTkButton(self.row(), text="🧾 Checkout & Print Invoice", height=46,
                      font=("Arial", 16, "bold"), command=checkout).pack(side="left", padx=4)

    def page_sales(self):
        self.page("🛒 Sales History (select a bill to reprint invoice)")
        rows = db.sales_report("2000-01-01", today())[:200]
        t = ttk.Treeview(self.main, columns=["Invoice","Date","Branch","Customer","Total","Paid","Mode"],
                         show="headings", height=20)
        for h in t["columns"]: t.heading(h, text=h); t.column(h, width=130)
        for r in rows:
            t.insert("", "end", iid=str(r["id"]), values=(r["invoice_no"], r["ts"][:16], r["branch"],
                     r["customer"], r["total"], r["paid"], r["payment_mode"]))
        t.pack(fill="x", padx=20, pady=8)
        def reprint():
            sel = t.selection()
            if not sel: messagebox.showerror("Select", "Please select a bill first"); return
            sale = db.sale_by_id(int(sel[0]))
            branch = db.branch_by_id(sale["branch_id"])
            cust = db.customer_by_id(sale["customer_id"]) if sale.get("customer_id") else None
            path = printing.invoice_pdf(db, sale, db.sale_items(sale["id"]), branch, cust, thermal=True)
            printing.open_file(path)
        ctk.CTkButton(self.row(), text="🖨️ Reprint Invoice", command=reprint).pack(side="left", padx=4)

    # ---------------- OFFICE ----------------
    def page_reports(self):
        self.page("🏢 Reports (Office)")
        f = self.row()
        d1 = self.entry(f, "From YYYY-MM-DD", 150); d1.insert(0, today()[:8] + "01")
        d2 = self.entry(f, "To YYYY-MM-DD", 150); d2.insert(0, today())
        holder = ctk.CTkFrame(self.main, fg_color="transparent"); holder.pack(fill="x")
        def show(headers, rows, title, totals=""):
            for w in holder.winfo_children(): w.destroy()
            t = ttk.Treeview(holder, columns=headers, show="headings", height=16)
            for h in headers: t.heading(h, text=h); t.column(h, width=140)
            for r in rows: t.insert("", "end", values=r)
            t.pack(fill="x", padx=20, pady=8)
            if totals: ctk.CTkLabel(holder, text=totals, font=("Arial", 15, "bold")).pack(anchor="w", padx=20)
            ctk.CTkButton(holder, text="🖨️ Print / PDF", command=lambda:
                printing.open_file(printing.report_pdf(db, title, headers, rows, totals))).pack(anchor="w", padx=20, pady=6)
        def sales_rep():
            rows = db.sales_report(d1.get(), d2.get())
            show(["Invoice","Date","Branch","Customer","Total","Paid","Mode"],
                 [(r["invoice_no"], r["ts"][:16], r["branch"], r["customer"], r["total"], r["paid"], r["payment_mode"]) for r in rows],
                 f"Sales Report {d1.get()} to {d2.get()}",
                 f"Total sales: {sum(r['total'] for r in rows):.2f}  Bills: {len(rows)}")
        def gst_rep():
            rows = db.gst_report(d1.get(), d2.get())
            show(["GST %","Taxable (incl)","GST Amount"],
                 [(r["gst_rate"], round(r["taxable_incl"],2), round(r["tax"],2)) for r in rows],
                 f"GST Report {d1.get()} to {d2.get()}",
                 f"Total GST: {sum(r['tax'] for r in rows):.2f}")
        def stock_rep():
            rows = db.stock_valuation()
            show(["Product","Branch","Qty","Cost","Value"],
                 [(r["name"], r["branch"], r["qty"], r["purchase_price"], round(r["value"],2)) for r in rows],
                 "Stock Valuation Report", f"Total stock value: {sum(r['value'] for r in rows):.2f}")
        def profit_rep():
            rows = db.profit_report(d1.get(), d2.get())
            show(["Date","Sales","Cost","Gross Profit"],
                 [(r["day"], round(r["sales"],2), round(r["cost"],2), round(r["sales"]-r["cost"],2)) for r in rows],
                 f"Profit Report {d1.get()} to {d2.get()}",
                 f"Gross profit: {sum(r['sales']-r['cost'] for r in rows):.2f}")
        for label, fn in [("Sales Report", sales_rep), ("GST Report", gst_rep),
                          ("Stock Valuation", stock_rep), ("Profit Report", profit_rep)]:
            ctk.CTkButton(f, text=label, command=fn).pack(side="left", padx=4)
        sales_rep()

    def page_parties(self):
        self.page("🏢 Customers & Suppliers")
        f = self.row()
        name = self.entry(f, "Name", 200); phone = self.entry(f, "Phone", 140); addr = self.entry(f, "Address", 220)
        def add(table):
            db.add_party(table, name.get(), phone.get(), addr.get()); self.page_parties()
        ctk.CTkButton(f, text="Add Customer", command=lambda: add("customers")).pack(side="left", padx=4)
        ctk.CTkButton(f, text="Add Supplier", command=lambda: add("suppliers")).pack(side="left", padx=4)
        ctk.CTkLabel(self.main, text="Customers (balance = udhaar due)", font=("Arial", 15, "bold")).pack(anchor="w", padx=20, pady=(12,0))
        self.table(["Name","Phone","Address","Balance Due"],
                   [(c["name"], c["phone"], c["address"], c["balance"]) for c in db.customers()], 8)
        f2 = self.row()
        pay_name = self.entry(f2, "Payment: customer/supplier name", 260)
        pay_amt = self.entry(f2, "Amount received/paid", 160)
        def record(table):
            parties = db.customers() if table == "customers" else db.suppliers()
            match = next((x for x in parties if x["name"].lower() == pay_name.get().strip().lower()), None)
            if not match: messagebox.showerror("Not found", "Type the exact name from the list"); return
            try:
                updated = db.record_payment(table, match["id"], float(pay_amt.get() or 0))
                messagebox.showinfo("Payment recorded", f"{match['name']} balance is now {updated['balance']:.2f}.")
                self.page_parties()
            except Exception as e: messagebox.showerror("Error", str(e))
        ctk.CTkButton(f2, text="💰 Payment received from customer", command=lambda: record("customers")).pack(side="left", padx=4)
        ctk.CTkButton(f2, text="💸 Payment made to supplier", command=lambda: record("suppliers")).pack(side="left", padx=4)
        ctk.CTkLabel(self.main, text="Suppliers (balance = payable)", font=("Arial", 15, "bold")).pack(anchor="w", padx=20, pady=(12,0))
        self.table(["Name","Phone","Address","Payable"],
                   [(s["name"], s["phone"], s["address"], s["balance"]) for s in db.suppliers()], 8)

    def page_expenses(self):
        self.page("🏢 Expenses")
        f = self.row(); cb, m = self.branch_picker(f)
        cat = self.entry(f, "Category (Rent/Salary/...)", 200); amt = self.entry(f, "Amount", 110)
        note = self.entry(f, "Note", 220)
        def add():
            db.add_expense(m[cb.get()], cat.get(), float(amt.get() or 0), note.get(), USER["id"]); self.page_expenses()
        ctk.CTkButton(f, text="Add Expense", command=add).pack(side="left", padx=4)
        rows = db.expenses_list()
        self.table(["Date","Branch","Category","Amount","Note"],
                   [(r["ts"][:16], r["branch"], r["category"], r["amount"], r["note"]) for r in rows], 16)

    def page_admin(self):
        self.page("🏢 Branches & Users (Office)")
        f = self.row()
        bname = self.entry(f, "Branch name", 220)
        btype = ctk.CTkComboBox(f, values=["Store", "Shop", "Office"], width=110); btype.pack(side="left", padx=4)
        baddr = self.entry(f, "Address", 220)
        def add_branch():
            db.add_branch(bname.get(), btype.get(), baddr.get()); self.page_admin()
        ctk.CTkButton(f, text="Add Branch", command=add_branch).pack(side="left", padx=4)
        self.table(["Branch","Type","Address","Phone"],
                   [(b["name"], b["type"], b["address"], b["phone"]) for b in self.branches()], 6)
        f2 = self.row()
        uname = self.entry(f2, "User full name", 180); uuser = self.entry(f2, "Username", 130)
        upass = self.entry(f2, "Password", 130)
        urole = ctk.CTkComboBox(f2, values=["Admin","Manager","Cashier","StoreKeeper"], width=140); urole.pack(side="left", padx=4)
        cb, m = self.branch_picker(f2)
        def add_user():
            try:
                db.add_user(uname.get(), uuser.get(), upass.get(), urole.get(), m[cb.get()]); self.page_admin()
            except Exception as e: messagebox.showerror("Error", str(e))
        ctk.CTkButton(f2, text="Add User", command=add_user).pack(side="left", padx=4)
        self.table(["User","Username","Role","Branch"],
                   [(u["name"], u["username"], u["role"], u["branch"]) for u in db.users_list()], 8)

    # ---------------- barcode & labels ----------------
    def page_labels(self):
        self.page("🏷️ Barcode Generation & Label Printing")
        ctk.CTkLabel(self.main, text="Label customisation", font=("Arial", 16, "bold")).pack(anchor="w", padx=20)
        f = self.row()
        w = self.entry(f, "Label width mm", 130); w.insert(0, db.setting("label_width_mm", "50"))
        h = self.entry(f, "Label height mm", 130); h.insert(0, db.setting("label_height_mm", "30"))
        copies = self.entry(f, "Copies each", 110); copies.insert(0, "1")
        show_price = ctk.CTkCheckBox(f, text="Show price"); show_price.pack(side="left", padx=6)
        show_mrp = ctk.CTkCheckBox(f, text="Show MRP"); show_mrp.pack(side="left", padx=6)
        show_name = ctk.CTkCheckBox(f, text="Show name"); show_name.pack(side="left", padx=6)
        for cbx, key in [(show_price,"label_show_price"),(show_mrp,"label_show_mrp"),(show_name,"label_show_name")]:
            if db.setting(key, "1") == "1": cbx.select()
        def save_label_settings():
            try:
                db.set_setting("label_width_mm", w.get() or "50"); db.set_setting("label_height_mm", h.get() or "30")
                db.set_setting("label_show_price", "1" if show_price.get() else "0")
                db.set_setting("label_show_mrp", "1" if show_mrp.get() else "0")
                db.set_setting("label_show_name", "1" if show_name.get() else "0")
                if hasattr(db, "_settings"):
                    db._settings.update({"label_width_mm": w.get() or "50", "label_height_mm": h.get() or "30",
                        "label_show_price": "1" if show_price.get() else "0",
                        "label_show_mrp": "1" if show_mrp.get() else "0",
                        "label_show_name": "1" if show_name.get() else "0"})
                messagebox.showinfo("Saved", "Label settings saved.")
            except Exception:
                # Online mode mein sirf Admin settings badal sakta hai - is session ke liye local apply
                if hasattr(db, "_settings"):
                    db._settings.update({"label_width_mm": w.get() or "50", "label_height_mm": h.get() or "30",
                        "label_show_price": "1" if show_price.get() else "0",
                        "label_show_mrp": "1" if show_mrp.get() else "0",
                        "label_show_name": "1" if show_name.get() else "0"})
                messagebox.showinfo("Applied", "Label settings applied for this session (only Admin can save permanently).")
        ctk.CTkButton(f, text="Save Label Settings", command=save_label_settings).pack(side="left", padx=6)
        ctk.CTkLabel(self.main, text="Select products (Ctrl+click for multiple), then print labels",
                     text_color="gray").pack(anchor="w", padx=20, pady=(14, 0))
        products = db.products()
        t = ttk.Treeview(self.main, columns=["Product","Barcode","Sell","MRP","Stock"], show="headings",
                         height=16, selectmode="extended")
        for htxt in t["columns"]: t.heading(htxt, text=htxt); t.column(htxt, width=160)
        for p in products:
            t.insert("", "end", iid=str(p["id"]), values=(p["name"], p["barcode"], p["sale_price"], p["mrp"], p["total_stock"]))
        t.pack(fill="x", padx=20, pady=8)
        def print_labels():
            ids = [int(i) for i in t.selection()]
            if not ids: messagebox.showerror("Select", "Select at least one product"); return
            save_label_settings()
            chosen = [p for p in products if p["id"] in ids]
            path = printing.labels_pdf(db, chosen, copies_each=int(copies.get() or 1))
            printing.open_file(path)
            messagebox.showinfo("Labels ready", f"Label PDF opened for printing:\n{path}")
        ctk.CTkButton(self.row(), text="🖨️ Print Labels", height=44, font=("Arial", 15, "bold"),
                      command=print_labels).pack(side="left", padx=4)


    # ---------------- organization ----------------
    def page_organization(self):
        self.page("🏢 Organization Details")
        ctk.CTkLabel(self.main, text="These details appear automatically on every invoice, label and report — save once, updates everywhere.",
                     text_color="gray").pack(anchor="w", padx=20, pady=(0, 8))
        org = db.get_organization()
        self._org_logo = org.get("logo", "")
        fields = [("name","Organization / Company name*"),("tagline","Tagline"),("address","Address"),
                  ("city","City"),("state","State"),("country","Country"),("pincode","PIN code"),
                  ("phone","Phone"),("email","Email"),("website","Website"),
                  ("gstin","GSTIN"),("pan","PAN"),("license","License / Registration no"),
                  ("bank_details","Bank details (for invoice)"),("currency","Currency symbol"),
                  ("brand_color","Brand color (e.g. #1877f2)"),("invoice_footer","Invoice footer note")]
        entries = {}
        for key, label in fields:
            f = self.row(); ctk.CTkLabel(f, text=label, width=230).pack(side="left")
            e = self.entry(f, label, 420); e.insert(0, org.get(key, "") or ""); entries[key] = e
        # logo upload + preview
        f = self.row(); ctk.CTkLabel(f, text="Logo (PNG/JPG, max ~500KB)", width=230).pack(side="left")
        self._logo_label = ctk.CTkLabel(f, text="(no logo)" if not self._org_logo else "Logo set ✔")
        self._logo_label.pack(side="left", padx=6)
        def pick_logo():
            import base64
            path = filedialog.askopenfilename(filetypes=[("Images", "*.png *.jpg *.jpeg *.webp")])
            if not path: return
            data = open(path, "rb").read()
            if len(data) > 500_000:
                messagebox.showerror("Logo too large", "Keep the logo under 500KB."); return
            ext = path.rsplit(".", 1)[-1].lower().replace("jpg", "jpeg")
            self._org_logo = f"data:image/{ext};base64," + base64.b64encode(data).decode()
            self._logo_label.configure(text=f"Logo selected ✔ ({len(data)//1024} KB)")
        ctk.CTkButton(f, text="📷 Upload Logo", command=pick_logo).pack(side="left", padx=6)
        def remove_logo():
            self._org_logo = ""; self._logo_label.configure(text="(no logo)")
        ctk.CTkButton(f, text="Remove", fg_color="#8b2020", command=remove_logo).pack(side="left", padx=6)
        def save():
            data = {k: e.get().strip() for k, e in entries.items()}
            data["logo"] = self._org_logo
            if not data["name"]:
                messagebox.showerror("Name required", "Please enter the organization name."); return
            try:
                db.save_organization(data)
                messagebox.showinfo("Saved ✔", "Organization details saved.\nInvoices, labels and reports will now use these details.")
                self.page_organization()
            except Exception as e:
                messagebox.showerror("Error", str(e))
        ctk.CTkButton(self.row(), text="💾 Save Organization Details", height=46,
                      font=("Arial", 15, "bold"), command=save).pack(side="left", padx=4)
        # live preview card
        ctk.CTkLabel(self.main, text="Invoice header preview", font=("Arial", 15, "bold")).pack(anchor="w", padx=20, pady=(16, 4))
        card = ctk.CTkFrame(self.main, corner_radius=12); card.pack(fill="x", padx=20, pady=6)
        ctk.CTkLabel(card, text=org.get("name") or "Organization Name", font=("Arial", 20, "bold")).pack(pady=(12, 0))
        if org.get("tagline"): ctk.CTkLabel(card, text=org["tagline"], text_color="gray").pack()
        addr = ", ".join(x for x in [org.get("address",""), org.get("city",""), org.get("state",""), org.get("pincode","")] if x)
        if addr: ctk.CTkLabel(card, text=addr).pack()
        contact = " • ".join(x for x in [org.get("phone",""), org.get("email",""), org.get("website","")] if x)
        if contact: ctk.CTkLabel(card, text=contact).pack()
        if org.get("gstin"): ctk.CTkLabel(card, text=f"GSTIN: {org['gstin']}").pack(pady=(0, 12))
        else: ctk.CTkLabel(card, text="").pack(pady=(0, 6))

    # ---------------- settings ----------------
    def page_settings(self):
        self.page("⚙️ App Settings")
        def section(title):
            ctk.CTkLabel(self.main, text=title, font=("Arial", 17, "bold"),
                         text_color="#4da3ff").pack(anchor="w", padx=20, pady=(18, 6))
        def labeled(label, widget_fn):
            f = self.row(); ctk.CTkLabel(f, text=label, width=260).pack(side="left")
            w = widget_fn(f); return w

        # ---- Appearance ----
        section("🎨 Appearance")
        appearance = labeled("Mode (Dark / Light)", lambda f: ctk.CTkComboBox(
            f, values=["dark", "light", "system"], width=200))
        appearance.set(PREFS.get("appearance", "dark")); appearance.pack(side="left", padx=4)
        theme = labeled("Theme color", lambda f: ctk.CTkComboBox(
            f, values=["blue", "green", "dark-blue"], width=200))
        theme.set(PREFS.get("theme", "blue")); theme.pack(side="left", padx=4)

        # ---- POS & Invoice ----
        section("🛒 POS & Invoice")
        pay_mode = labeled("Default payment mode", lambda f: ctk.CTkComboBox(
            f, values=["Cash", "UPI", "Card", "Credit"], width=200))
        pay_mode.set(PREFS.get("default_payment", "Cash")); pay_mode.pack(side="left", padx=4)
        inv_size = labeled("Invoice size", lambda f: ctk.CTkComboBox(
            f, values=["Thermal 80mm", "A4"], width=200))
        inv_size.set(PREFS.get("invoice_size", "Thermal 80mm")); inv_size.pack(side="left", padx=4)
        auto_print = labeled("Auto-open invoice after checkout", lambda f: ctk.CTkCheckBox(f, text=""))
        if PREFS.get("auto_print", True): auto_print.select()
        auto_print.pack(side="left", padx=4)
        fields = [("company_name","Company name"),("company_address","Address"),("company_phone","Phone"),
                  ("company_gstin","GSTIN"),("currency","Currency symbol"),("invoice_footer","Invoice footer")]
        entries = {}
        for key, label in fields:
            e = labeled(label, lambda f, l=label: ctk.CTkEntry(f, placeholder_text=l, width=380))
            e.insert(0, db.setting(key)); e.pack(side="left", padx=4); entries[key] = e

        # ---- Security / session ----
        section("🔐 Security & Session")
        idle = labeled("Auto-logout (idle minutes)", lambda f: ctk.CTkEntry(f, width=120))
        idle.insert(0, str(PREFS.get("idle_minutes", 15))); idle.pack(side="left", padx=4)
        f = self.row()
        cur_pw = ctk.CTkEntry(f, placeholder_text="Current password", show="•", width=200); cur_pw.pack(side="left", padx=4)
        new_pw = ctk.CTkEntry(f, placeholder_text="New password (min 8)", show="•", width=220); new_pw.pack(side="left", padx=4)
        def change_pw():
            try:
                db.change_password(USER["id"], cur_pw.get(), new_pw.get())
                messagebox.showinfo("Done", "Password changed.")
                cur_pw.delete(0, "end"); new_pw.delete(0, "end")
            except Exception as e:
                messagebox.showerror("Error", str(e))
        ctk.CTkButton(f, text="Change Password", command=change_pw).pack(side="left", padx=4)

        # ---- Connection (online / offline) ----
        section("🌐 Connection (Online / Offline)")
        mode_label = "ONLINE — " + API_URL if API_URL else "OFFLINE — local database"
        ctk.CTkLabel(self.main, text=f"Current mode: {mode_label}", text_color="gray").pack(anchor="w", padx=20)
        api_entry = labeled("Server address (api_url)", lambda f: ctk.CTkEntry(
            f, placeholder_text="https://your-server:8000  (blank = offline)", width=420))
        api_entry.insert(0, API_URL); api_entry.pack(side="left", padx=4)
        def save_connection():
            url = api_entry.get().strip()
            cfg_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
            if url:
                from core.api_client import ApiClient
                try:
                    ApiClient(url)  # HTTPS check
                except Exception as e:
                    messagebox.showerror("Invalid address", str(e)); return
                _json.dump({"api_url": url}, open(cfg_path, "w"))
                messagebox.showinfo("Saved", "Online mode saved. Please restart the app.")
            else:
                if os.path.exists(cfg_path): os.remove(cfg_path)
                messagebox.showinfo("Saved", "Offline mode saved. Please restart the app.")
        ctk.CTkButton(self.row(), text="💾 Save Connection", command=save_connection).pack(side="left", padx=4)

        # ---- Backup / restore ----
        section("🗄️ Backup & Restore")
        def backup():
            try:
                dest = filedialog.asksaveasfilename(defaultextension=".db", initialfile="multistore-backup.db")
                if dest: db.backup(dest); messagebox.showinfo("Backup done", dest)
            except Exception as e: messagebox.showerror("Error", str(e))
        def restore():
            if API_URL:
                messagebox.showerror("Online mode", "In online mode, restore is done on the server."); return
            src = filedialog.askopenfilename(filetypes=[("Database", "*.db")])
            if not src: return
            if not messagebox.askyesno("Restore", "Current data will be replaced by the backup file. Are you sure?"): return
            import shutil
            shutil.copy(src, db.path)
            messagebox.showinfo("Restore done", "Please restart the app.")
        f = self.row()
        ctk.CTkButton(f, text="🗄️ Backup Database", command=backup).pack(side="left", padx=4)
        ctk.CTkButton(f, text="♻️ Restore Backup", command=restore).pack(side="left", padx=4)

        # ---- Save all ----
        def save_all():
            PREFS.update({"appearance": appearance.get(), "theme": theme.get(),
                          "default_payment": pay_mode.get(), "invoice_size": inv_size.get(),
                          "auto_print": bool(auto_print.get()),
                          "idle_minutes": int(idle.get() or 15)})
            save_prefs()
            ctk.set_appearance_mode(appearance.get())
            try:
                for k, e in entries.items(): db.set_setting(k, e.get())
                messagebox.showinfo("Saved ✔", "All settings saved. Theme color applies after restart.")
            except Exception:
                messagebox.showinfo("Saved ✔", "App settings saved. In online mode, only Admin can change company settings.")
        ctk.CTkButton(self.row(), text="💾 Save All Settings", height=48,
                      font=("Arial", 16, "bold"), command=save_all).pack(side="left", padx=4, pady=16)

if __name__ == "__main__":
    App().mainloop()
