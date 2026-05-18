# 🦅 Eagle Pharmacy ERP — Full-Stack System

A complete Tally-like accounting & inventory ERP built specifically for
**Eagle Pharmacy**, powered by **Python Flask + SQLite3**.

---

## 📁 Project Structure

```
eagle-pharmacy-py/
├── app.py              ← Flask backend (all API routes)
├── database.py         ← DB schema, seed data, connection helper
├── requirements.txt    ← Python dependencies
├── eagle_pharmacy.db   ← SQLite database (auto-created on first run)
└── public/
    └── index.html      ← Full frontend (Eagle Pharmacy branded)
```

---

## 🚀 Quick Start

### 1. Install dependencies
```bash
pip install -r requirements.txt
# or
pip install flask flask-cors
```

### 2. Run the server
```bash
python app.py
```

### 3. Open in browser
```
http://localhost:5000
```

The database is **auto-created and seeded** on first run with:
- Eagle Pharmacy company profile (Kampala, Uganda)
- 15 medicines (Amoxicillin, Paracetamol, Metformin, Insulin, etc.)
- 8 parties (City Hospital, Nakasero Medical, distributors)
- Sample sales, purchase, receipt & payment vouchers
- Full chart of accounts (Tally-style hierarchy)

---

## 📡 API Reference

### 🏠 Core
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/health` | Health check |
| GET | `/api/dashboard` | KPIs, trends, alerts |

### 📋 Vouchers (Module 2)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/vouchers` | List with search/filter/pagination |
| GET | `/api/vouchers/:id` | Single voucher + line items + ledger entries |
| POST | `/api/vouchers` | Create any voucher type |
| PUT | `/api/vouchers/:id` | Update voucher |
| POST | `/api/vouchers/:id/cancel` | Cancel voucher |
| GET | `/api/vouchers/next-number/:type` | Auto-generate voucher number |

**Query params for GET /api/vouchers:**
- `type` — Sales | Purchase | Receipt | Payment | Journal
- `search` — search voucher_no, party, narration
- `status` — Posted | Draft | Cancelled
- `from_date`, `to_date` — date range filter
- `page`, `limit` — pagination

**POST /api/vouchers body:**
```json
{
  "voucher_type": "Sales",
  "date": "2025-05-18",
  "party_id": 1,
  "narration": "Being sale of medicines",
  "status": "Posted",
  "items": [
    {
      "stock_item_id": 1,
      "description": "Amoxicillin 500mg",
      "hsn_code": "30049099",
      "qty": 10,
      "unit": "Tablet",
      "rate": 75,
      "discount_pct": 0,
      "amount": 750,
      "gst_rate": 12,
      "cgst_amt": 45,
      "sgst_amt": 45,
      "igst_amt": 0,
      "total": 840
    }
  ],
  "ledger_entries": [
    { "ledger_id": 30, "entry_type": "Dr", "amount": 840 },
    { "ledger_id": 11, "entry_type": "Cr", "amount": 750 },
    { "ledger_id": 4,  "entry_type": "Cr", "amount": 90 }
  ]
}
```

### 📒 Ledger Accounts (Module 3)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/ledger-accounts` | All accounts with balances |
| GET | `/api/ledger-accounts/:id` | Account + all entries + running balance |
| POST | `/api/ledger-accounts` | Create account |
| PUT | `/api/ledger-accounts/:id` | Update account |

### 🗂 Account Groups (Module 4)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/account-groups` | Hierarchical groups with balances |
| POST | `/api/account-groups` | Create group |

### 💊 Stock Items / Medicines (Module 5)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/stock-items` | List with search, category filter, low-stock filter |
| GET | `/api/stock-items/:id` | Item + batches + movement history |
| POST | `/api/stock-items` | Create medicine |
| PUT | `/api/stock-items/:id` | Update medicine |
| GET | `/api/stock-categories` | All categories |

**Query params:**
- `search` — name, salt, barcode, HSN
- `category_id` — filter by category
- `low_stock=1` — only low/out of stock items
- `page`, `limit`

### 👥 Parties (Module 6)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/parties` | List customers & vendors |
| GET | `/api/parties/:id` | Party + recent vouchers + outstanding |
| POST | `/api/parties` | Create party (auto-creates ledger) |
| PUT | `/api/parties/:id` | Update party |

### 💰 Outstanding Bills
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/outstanding/:party_id` | Open bills for receipt/payment allocation |

### 📊 Reports
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/reports/balance-sheet` | Assets vs Liabilities |
| GET | `/api/reports/profit-loss` | Income vs Expenditure |
| GET | `/api/reports/gst/gstr1` | GSTR-1 invoice-wise |
| GET | `/api/reports/gst/gstr3b` | GSTR-3B net payable |

**Query params for reports:**
- `date` — as-of date (balance sheet)
- `from_date`, `to_date` — period (P&L, GST)

### ⚙️ Company Setup (Module 13)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/company` | Company profile + feature toggles |
| PUT | `/api/company` | Update settings |

### 🔍 Batch Tracking
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/batches` | List batches (filter by item_id, expiring_days) |
| POST | `/api/batches` | Add new batch |

### 🔍 Global Search
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/search?q=amoxicillin` | Search across vouchers, parties, medicines |

---

## 🗄️ Database Schema (13 Tables)

```
company               — Company profile & feature flags
account_groups        — Hierarchical chart of accounts groups
ledger_accounts       — Individual ledger accounts (double-entry)
ledger_entries        — All Dr/Cr postings (double-entry journal)
parties               — Customers & vendors with drug license
stock_categories      — Medicine category tree
stock_items           — Medicine master (HSN, GST, batch tracking flags)
stock_batches         — Batch-wise inventory (mfg/exp dates, qty)
stock_movements       — Every stock in/out with running balance
vouchers              — Master for all voucher types
voucher_items         — Line items for each voucher
bill_outstanding      — Bill-wise receivables & payables tracking
payment_allocations   — Receipt/payment linked to specific bills
voucher_sequences     — Auto-numbering per voucher type per FY
gst_rates             — GST rate master (0%, 5%, 12%, 18%)
```

---

## 🏗️ Architecture

```
Browser (index.html)
    │  fetch('/api/...')
    ▼
Flask app.py (REST API)
    │  get_db() / conn.execute()
    ▼
SQLite (eagle_pharmacy.db)
```

**Key design decisions:**
- **Double-entry accounting** — every voucher posts balanced Dr/Cr ledger entries
- **Automatic stock movements** — posting a sales/purchase voucher auto-adjusts stock_items.current_qty
- **Bill-wise outstanding** — every Sales/Purchase voucher creates a bill_outstanding record, cleared on Receipt/Payment
- **Batch tracking** — pharmaceutical-grade: every batch has mfg_date, exp_date, qty
- **Voucher sequences** — per-type, per-FY auto-numbering (SI-2025-0001, PI-2025-0001, etc.)

---

## 🔧 Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DB_PATH` | `eagle_pharmacy.db` | SQLite file path |
| `PORT` | `5000` | Server port |
| `DEBUG` | `true` | Flask debug mode |

```bash
# Production-like run
DB_PATH=/data/eagle.db PORT=8080 DEBUG=false python app.py
```

---

## 🌐 CORS & Deployment

For **development** with a separate frontend dev server (e.g. running `index.html` on port 3000):
```python
# Already configured in app.py:
CORS(app)  # allows all origins
```

For **production**, restrict CORS:
```python
CORS(app, origins=["https://yourdomain.com"])
```

To deploy on a Linux server:
```bash
pip install gunicorn
gunicorn -w 4 -b 0.0.0.0:8080 app:app
```

---

## 📦 Seeded Data Summary

### Medicines (15 items)
- Amoxicillin 500mg, Paracetamol 500mg, Metformin 500mg
- Amlodipine 5mg, Azithromycin 500mg, Cetirizine 10mg
- ORS Sachet, Vitamin C 500mg, Omeprazole 20mg
- Ibuprofen 400mg, Insulin Glargine, Surgical Gloves
- Hand Sanitizer 500mL, BP Monitor Digital, Dexamethasone 4mg

### Parties
**Customers:** City Hospital, Nakasero Medical Centre, Mulago Pharmacy, Walk-in Customers
**Vendors:** Kampala Pharma Distributors, Uganda Medical Supplies, Medipharm Uganda, PharmaCare Distributors

### Chart of Accounts (Tally-style)
- Capital Account, Bank Accounts (Stanbic + MTN Mobile Money)
- Sales – Retail, Sales – Wholesale
- Purchase – Medicines, Purchase – Consumables
- GST Payable/Receivable, Staff Salaries, Shop Rent, etc.

---

## 🩺 Pharmacy-Specific Features

- **Drug License tracking** on parties (customers & vendors)
- **Schedule H / Narcotic flags** on medicines
- **Prescription required** flag
- **Batch tracking** with manufacturing & expiry dates
- **Low stock alerts** with reorder level monitoring
- **Expiry date alerts** (configurable days ahead)
- **HSN code** on all medicines for GST compliance
- **MRP vs Sale Rate** tracking

---

*Eagle Pharmacy ERP — Built for Kampala, Uganda 🦅*
# eagle-pharmacy
