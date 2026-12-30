"""Barcode generation/customisation, label printing, invoice & report PDFs.
Uses python-barcode + reportlab. PDFs open in the default viewer for printing
(any printer: A4, thermal 80mm, label printer)."""
import os, datetime
from barcode import EAN13, Code128
from barcode.writer import ImageWriter

OUT = os.path.join(os.path.dirname(__file__), "..", "prints")

def ean13_check_digit(digits12: str) -> str:
    s = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(digits12))
    return str((10 - s % 10) % 10)

def generate_barcode(prefix="890"):
    """Unique EAN-13: prefix + timestamp-based serial + check digit."""
    serial = datetime.datetime.now().strftime("%y%m%d%H%M")[-9:]
    base = (prefix + serial)[:12].ljust(12, "0")
    return base + ean13_check_digit(base)

def barcode_image(code, path, fmt="EAN13"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cls = EAN13 if fmt == "EAN13" and len(code) == 13 and code.isdigit() else Code128
    code_obj = cls(code[:12] if cls is EAN13 else code, writer=ImageWriter())
    return code_obj.save(path.replace(".png", ""), options={
        "module_width": 0.32, "module_height": 11, "font_size": 9, "text_distance": 3,
        "quiet_zone": 2, "write_text": True})

def _pdf(path, pagesize):
    from reportlab.pdfgen import canvas
    os.makedirs(OUT, exist_ok=True)
    return canvas.Canvas(path, pagesize=pagesize)

def labels_pdf(db, items, copies_each=1):
    """items: list of product dicts. Label size/show-fields from settings (customisable)."""
    from reportlab.lib.units import mm
    w = float(db.setting("label_width_mm", "50")) * mm
    h = float(db.setting("label_height_mm", "30")) * mm
    show_name = db.setting("label_show_name", "1") == "1"
    show_price = db.setting("label_show_price", "1") == "1"
    show_mrp = db.setting("label_show_mrp", "1") == "1"
    company = db.setting("company_name", "MultiStore Pro")
    cur = db.setting("currency", "Rs.")
    path = os.path.join(OUT, f"labels-{datetime.datetime.now():%Y%m%d%H%M%S}.pdf")
    c = _pdf(path, (w, h))
    for p in items:
        for _ in range(copies_each):
            y = h - 4*mm
            c.setFont("Helvetica-Bold", 7); c.drawCentredString(w/2, y, company); y -= 3.2*mm
            if show_name:
                c.setFont("Helvetica-Bold", 8)
                c.drawCentredString(w/2, y, p["name"][:32]); y -= 3.4*mm
            img = barcode_image(p["barcode"], os.path.join(OUT, f"bc-{p['barcode']}.png"))
            c.drawImage(img, 4*mm, y - 13*mm, width=w - 8*mm, height=13*mm, mask="auto")
            y -= 15*mm
            c.setFont("Helvetica-Bold", 9)
            price = f"{cur} {p['sale_price']:.2f}" if show_price else ""
            mrp = f"  MRP {cur} {p['mrp']:.2f}" if show_mrp and p.get("mrp") else ""
            if price or mrp: c.drawCentredString(w/2, max(y, 2.5*mm), price + mrp)
            c.showPage()
    c.save(); return path

def invoice_pdf(db, sale, items, branch, customer=None, thermal=True):
    from reportlab.lib.units import mm
    from reportlab.lib.pagesizes import A4
    width = 80*mm if thermal else A4[0]
    height = (120 + len(items)*8)*mm if thermal else A4[1]
    path = os.path.join(OUT, f"{sale['invoice_no']}.pdf")
    c = _pdf(path, (width, height))
    cur = db.setting("currency", "Rs.")
    x, y = 6*mm, height - 8*mm
    def line(text, size=9, bold=False, center=False, dy=4.2*mm):
        nonlocal y
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        (c.drawCentredString(width/2, y, text) if center else c.drawString(x, y, text))
        y -= dy
    org = db.get_organization() if hasattr(db, "get_organization") else {}
    line(org.get("name") or db.setting("company_name", "MultiStore Pro"), 13, True, True, 5*mm)
    if org.get("tagline"): line(org["tagline"], 8, False, True)
    line(branch["name"], 9, True, True)
    if org.get("phone") or org.get("email"):
        line(" • ".join(x for x in [org.get("phone",""), org.get("email","")] if x), 8, False, True)
    if branch.get("address"): line(branch["address"], 8, False, True)
    gstin = branch.get("gstin") or db.setting("company_gstin")
    if gstin: line(f"GSTIN: {gstin}", 8, False, True)
    line("-" * 42, 8, False, True)
    line(f"Invoice: {sale['invoice_no']}    {sale['ts'][:16]}", 8)
    if customer: line(f"Customer: {customer['name']} {customer.get('phone','')}", 8)
    line("-" * 42, 8, False, True)
    line(f"{'Item':<22}{'Qty':>5}{'Rate':>9}{'Amt':>11}", 8, True)
    for i in items:
        line(f"{i['name'][:22]:<22}{i['qty']:>5g}{i['rate']:>9.2f}{i['amount']:>11.2f}", 8)
    line("-" * 42, 8, False, True)
    line(f"Subtotal: {cur} {sale['subtotal']:.2f}", 9)
    if sale["discount"]: line(f"Discount: -{cur} {sale['discount']:.2f}", 9)
    line(f"GST (included): {cur} {sale['tax']:.2f}", 8)
    line(f"TOTAL: {cur} {sale['total']:.2f}", 12, True, False, 6*mm)
    line(f"Paid ({sale['payment_mode']}): {cur} {sale['paid']:.2f}", 9)
    if sale["paid"] > sale["total"]: line(f"Change: {cur} {sale['paid']-sale['total']:.2f}", 9)
    if sale["paid"] < sale["total"]: line(f"Balance due: {cur} {sale['total']-sale['paid']:.2f}", 9, True)
    line("-" * 42, 8, False, True)
    if org.get("bank_details"): line(org["bank_details"][:60], 7, False, True)
    line(org.get("invoice_footer") or db.setting("invoice_footer", "Thank you!"), 8, False, True)
    c.showPage(); c.save(); return path

def report_pdf(db, title, headers, rows, totals=None):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    path = os.path.join(OUT, f"report-{datetime.datetime.now():%Y%m%d%H%M%S}.pdf")
    c = _pdf(path, A4); W, H = A4
    def header(y):
        c.setFont("Helvetica-Bold", 14); c.drawString(15*mm, y, db.setting("company_name", "MultiStore Pro")); y -= 7*mm
        c.setFont("Helvetica-Bold", 11); c.drawString(15*mm, y, title); y -= 5*mm
        c.setFont("Helvetica", 8); c.drawString(15*mm, y, f"Generated: {datetime.datetime.now():%d %b %Y %H:%M}"); y -= 8*mm
        c.setFont("Helvetica-Bold", 8.5)
        colw = (W - 30*mm) / max(len(headers), 1)
        for i, htxt in enumerate(headers): c.drawString(15*mm + i*colw, y, str(htxt)[:26])
        return y - 3*mm, colw
    y, colw = header(H - 15*mm)
    c.setFont("Helvetica", 8.5)
    for r in rows:
        if y < 18*mm:
            c.showPage(); y, colw = header(H - 15*mm); c.setFont("Helvetica", 8.5)
        for i, v in enumerate(r):
            txt = f"{v:.2f}" if isinstance(v, float) else str(v)
            c.drawString(15*mm + i*colw, y, txt[:30])
        y -= 5*mm
    if totals:
        y -= 3*mm; c.setFont("Helvetica-Bold", 10); c.drawString(15*mm, y, totals)
    c.showPage(); c.save(); return path

def open_file(path):
    import subprocess, sys
    real = os.path.realpath(path)
    if not real.startswith(os.path.realpath(OUT)) or not real.lower().endswith(".pdf"):
        raise ValueError("Only generated PDF files can be opened")
    if sys.platform.startswith("win"): os.startfile(path)  # noqa
    elif sys.platform == "darwin": subprocess.Popen(["open", path])
    else: subprocess.Popen(["xdg-open", path])
