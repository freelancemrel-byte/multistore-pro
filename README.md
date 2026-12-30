# MultiStore Pro — Windows Desktop Application (CustomTkinter + Python)

Multi-branch retail system with three work areas in one application:

## 1. 🏭 STORE — Multi-branch inventory
- Product master (SKU, barcode, category, unit, HSN, GST %, purchase/sale price, MRP)
- Branch-wise stock with low-stock alerts (red)
- Purchase entry (supplier, bill no, paid/udhaar) — stock auto-increases
- Branch transfer (Store → Shop) with insufficient-stock protection
- Stock ledger: every stock movement audited (sale/purchase/transfer/adjustment)
- Printable stock report per branch

## 2. 🛒 SHOP — Retail POS
- Barcode scanner support (scan = item added, USB scanner works as keyboard)
- Search by name/SKU/barcode, qty, discount, Cash/UPI/Card/Credit
- Customer udhaar (balance) tracking
- GST-inclusive billing, change calculation
- Thermal (80mm) invoice PDF printing with company name, GSTIN, footer
- Sales history

## 3. 🏢 OFFICE — Reports & management
- Dashboard: today's sales/purchases, stock value, dues, branch sales, low stock
- Reports with Print/PDF: Sales, GST, Stock Valuation, Profit (date range)
- Customers & suppliers with balances, expenses
- Branches (Store/Shop/Office type) and users with roles
  (Admin / Manager / Cashier / StoreKeeper), PBKDF2-hashed passwords
- Company settings + one-click database backup

## 🏷️ Barcode & label printing
- Auto-generate valid EAN-13 barcodes (check digit) for new products
- Label customisation: width/height (mm), show/hide name, price, MRP, copies
- Multi-select products → label PDF sized for label printers (default 50×30mm)

## Run (Windows)
1. Install Python 3.11+ from python.org (tick "Add to PATH")
2. Double-click `run.bat` — installs libraries and starts the app
3. Login: `admin / admin123` (change after first login), `store / store123`, `cashier / cashier123`

## Build a single .exe
Double-click `build_exe.bat` → `dist\MultiStorePro.exe` (no Python needed on target PC).

## Data & safety
- SQLite database at `data/multistore.db` (WAL mode, transactions, foreign keys)
- Every sale/purchase/transfer is atomic — overselling is blocked and rolled back
- Backup regularly from Settings → Backup Database
- Demo data (3 branches, 5 products) is seeded on first run; edit/delete as needed

## Tests
`python tests/test_core.py` — login, transfer, purchase, POS sale, oversell
protection, barcode validity, label/invoice/report PDF generation.

## 🌐 Online mode — one backend, three frontends connected
`backend/server.py` is a FastAPI (Python) server. Deploy it once; every PC
(Store, Shop POS, Office) connects to the same online database — a sale at
the shop instantly reduces stock seen by Store and Office.

### Deploy the backend (choose one)
- **VPS / own server (recommended):** copy this folder, then
  `docker compose up -d --build` → API on port 8000, data in a Docker volume.
  Put HTTPS in front (Caddy/Nginx) and set a strong `MULTISTORE_SECRET`.
- **Render / Railway:** new Web Service from this folder, build
  `pip install -r backend/requirements.txt`, start `python -m backend.server`.
  Note: free tiers may wipe the SQLite file on redeploy — use a persistent
  disk/volume, or a VPS, for real business data.
- **Local network (same shop):** on one PC run
  `pip install -r backend/requirements.txt && python -m backend.server`,
  other PCs use `http://<that-pc-ip>:8000`.

### Connect each frontend PC
Copy `config.example.json` to `config.json` next to `app.py` and set:
```json
{"api_url": "https://your-server-address:8000"}
```
Start the app as usual — login, products, POS, transfers and reports now all
run against the online server. Without `config.json` the app stays in
offline local-SQLite mode. API docs: open `http://server:8000/docs`.

## Screenshots

_Screenshots / demo video coming soon._

## Author

**Abhishek Kumar** — Web Developer (Next.js, React, TypeScript; ASP.NET Core & AWS developing)
[LinkedIn](https://www.linkedin.com/in/abhishek-kumar-web-developer/) · [GitHub](https://github.com/freelancemrel-byte)
