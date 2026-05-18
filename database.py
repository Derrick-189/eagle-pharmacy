"""
Eagle Pharmacy — Database Setup & Seed
SQLite3 schema covering all 13 modules
"""
import sqlite3
import os
from datetime import datetime, date, timedelta
import random

DB_PATH = os.environ.get("DB_PATH", "eagle_pharmacy.db")

# ──────────────────────────────────────────────
# Connection helper
# ──────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn

# ──────────────────────────────────────────────
# Schema creation
# ──────────────────────────────────────────────
SCHEMA = """
-- ── COMPANY SETTINGS ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS company (
    id                INTEGER PRIMARY KEY DEFAULT 1,
    name              TEXT NOT NULL DEFAULT 'Eagle Pharmacy',
    gstin             TEXT,
    pan               TEXT,
    drug_license_no   TEXT,
    address           TEXT,
    city              TEXT DEFAULT 'Kampala',
    state             TEXT DEFAULT 'Central',
    pincode           TEXT,
    phone             TEXT,
    email             TEXT,
    fy_start          TEXT DEFAULT '2025-04-01',
    currency          TEXT DEFAULT 'UGX',
    maintain_inventory INTEGER DEFAULT 1,
    enable_gst        INTEGER DEFAULT 1,
    enable_tds        INTEGER DEFAULT 0,
    multi_currency    INTEGER DEFAULT 0,
    bill_wise         INTEGER DEFAULT 1,
    logo_url          TEXT,
    created_at        TEXT DEFAULT (datetime('now')),
    updated_at        TEXT DEFAULT (datetime('now'))
);

-- ── ACCOUNT GROUPS (hierarchical) ────────────────────────
CREATE TABLE IF NOT EXISTS account_groups (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    parent_id   INTEGER REFERENCES account_groups(id),
    nature      TEXT NOT NULL CHECK(nature IN ('Asset','Liability','Income','Expense')),
    sequence    INTEGER DEFAULT 0,
    created_at  TEXT DEFAULT (datetime('now'))
);

-- ── LEDGER ACCOUNTS ────────────────────────────────────────
CREATE TABLE IF NOT EXISTS ledger_accounts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL UNIQUE,
    group_id        INTEGER NOT NULL REFERENCES account_groups(id),
    opening_balance REAL DEFAULT 0,
    opening_type    TEXT DEFAULT 'Dr' CHECK(opening_type IN ('Dr','Cr')),
    is_bank         INTEGER DEFAULT 0,
    is_cash         INTEGER DEFAULT 0,
    bank_name       TEXT,
    account_no      TEXT,
    ifsc            TEXT,
    gst_applicable  INTEGER DEFAULT 0,
    created_at      TEXT DEFAULT (datetime('now')),
    updated_at      TEXT DEFAULT (datetime('now'))
);

-- ── PARTIES (customers & vendors) ─────────────────────────
CREATE TABLE IF NOT EXISTS parties (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    type            TEXT NOT NULL CHECK(type IN ('Customer','Vendor','Both')),
    gstin           TEXT,
    pan             TEXT,
    drug_license_no TEXT,
    contact_person  TEXT,
    phone           TEXT,
    email           TEXT,
    address         TEXT,
    city            TEXT,
    state           TEXT,
    credit_limit    REAL DEFAULT 0,
    credit_days     INTEGER DEFAULT 30,
    ledger_id       INTEGER REFERENCES ledger_accounts(id),
    is_active       INTEGER DEFAULT 1,
    created_at      TEXT DEFAULT (datetime('now')),
    updated_at      TEXT DEFAULT (datetime('now'))
);

-- ── STOCK CATEGORIES ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS stock_categories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    parent_id   INTEGER REFERENCES stock_categories(id)
);

-- ── STOCK ITEMS (medicines & pharmacy products) ────────────
CREATE TABLE IF NOT EXISTS stock_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    category_id     INTEGER REFERENCES stock_categories(id),
    hsn_code        TEXT,
    barcode         TEXT UNIQUE,
    manufacturer    TEXT,
    salt_composition TEXT,
    pack_size       TEXT,
    unit            TEXT DEFAULT 'Strip',
    purchase_unit   TEXT DEFAULT 'Box',
    conversion_factor INTEGER DEFAULT 10,
    mrp             REAL DEFAULT 0,
    purchase_rate   REAL DEFAULT 0,
    sale_rate       REAL DEFAULT 0,
    gst_rate        REAL DEFAULT 12,
    is_schedule_h   INTEGER DEFAULT 0,
    is_narcotic     INTEGER DEFAULT 0,
    requires_prescription INTEGER DEFAULT 0,
    reorder_level   REAL DEFAULT 10,
    opening_qty     REAL DEFAULT 0,
    current_qty     REAL DEFAULT 0,
    ledger_id       INTEGER REFERENCES ledger_accounts(id),
    is_active       INTEGER DEFAULT 1,
    created_at      TEXT DEFAULT (datetime('now')),
    updated_at      TEXT DEFAULT (datetime('now'))
);

-- ── BATCH TRACKING ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS stock_batches (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id         INTEGER NOT NULL REFERENCES stock_items(id),
    batch_no        TEXT NOT NULL,
    mfg_date        TEXT,
    exp_date        TEXT NOT NULL,
    qty             REAL DEFAULT 0,
    purchase_rate   REAL DEFAULT 0,
    mrp             REAL DEFAULT 0,
    created_at      TEXT DEFAULT (datetime('now'))
);

-- ── VOUCHER SEQUENCES ─────────────────────────────────────
CREATE TABLE IF NOT EXISTS voucher_sequences (
    type        TEXT PRIMARY KEY,
    prefix      TEXT NOT NULL,
    current_no  INTEGER DEFAULT 0,
    fy          TEXT NOT NULL
);

-- ── VOUCHERS (master) ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS vouchers (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    voucher_no      TEXT NOT NULL UNIQUE,
    voucher_type    TEXT NOT NULL CHECK(voucher_type IN ('Sales','Purchase','Receipt','Payment','Journal','CreditNote','DebitNote')),
    date            TEXT NOT NULL,
    party_id        INTEGER REFERENCES parties(id),
    narration       TEXT,
    ref_no          TEXT,
    ref_date        TEXT,
    total_amount    REAL DEFAULT 0,
    total_tax       REAL DEFAULT 0,
    grand_total     REAL DEFAULT 0,
    status          TEXT DEFAULT 'Draft' CHECK(status IN ('Draft','Posted','Cancelled')),
    created_by      TEXT DEFAULT 'Admin',
    created_at      TEXT DEFAULT (datetime('now')),
    updated_at      TEXT DEFAULT (datetime('now'))
);

-- ── VOUCHER LINE ITEMS ─────────────────────────────────────
CREATE TABLE IF NOT EXISTS voucher_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    voucher_id      INTEGER NOT NULL REFERENCES vouchers(id) ON DELETE CASCADE,
    stock_item_id   INTEGER REFERENCES stock_items(id),
    batch_id        INTEGER REFERENCES stock_batches(id),
    description     TEXT,
    hsn_code        TEXT,
    qty             REAL DEFAULT 1,
    unit            TEXT DEFAULT 'Strip',
    rate            REAL DEFAULT 0,
    discount_pct    REAL DEFAULT 0,
    discount_amt    REAL DEFAULT 0,
    amount          REAL DEFAULT 0,
    gst_rate        REAL DEFAULT 12,
    cgst_amt        REAL DEFAULT 0,
    sgst_amt        REAL DEFAULT 0,
    igst_amt        REAL DEFAULT 0,
    total           REAL DEFAULT 0,
    sequence        INTEGER DEFAULT 0
);

-- ── DOUBLE-ENTRY LEDGER POSTINGS ──────────────────────────
CREATE TABLE IF NOT EXISTS ledger_entries (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    voucher_id      INTEGER NOT NULL REFERENCES vouchers(id) ON DELETE CASCADE,
    ledger_id       INTEGER NOT NULL REFERENCES ledger_accounts(id),
    entry_type      TEXT NOT NULL CHECK(entry_type IN ('Dr','Cr')),
    amount          REAL NOT NULL,
    narration       TEXT,
    date            TEXT NOT NULL,
    created_at      TEXT DEFAULT (datetime('now'))
);

-- ── BILL-WISE OUTSTANDING ─────────────────────────────────
CREATE TABLE IF NOT EXISTS bill_outstanding (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    voucher_id      INTEGER NOT NULL REFERENCES vouchers(id),
    party_id        INTEGER NOT NULL REFERENCES parties(id),
    bill_date       TEXT NOT NULL,
    due_date        TEXT,
    original_amount REAL NOT NULL,
    settled_amount  REAL DEFAULT 0,
    balance         REAL NOT NULL,
    status          TEXT DEFAULT 'Open' CHECK(status IN ('Open','Partial','Closed'))
);

-- ── RECEIPT/PAYMENT ALLOCATIONS ───────────────────────────
CREATE TABLE IF NOT EXISTS payment_allocations (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    payment_voucher_id  INTEGER NOT NULL REFERENCES vouchers(id),
    bill_outstanding_id INTEGER NOT NULL REFERENCES bill_outstanding(id),
    amount              REAL NOT NULL
);

-- ── STOCK MOVEMENTS ────────────────────────────────────────
CREATE TABLE IF NOT EXISTS stock_movements (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id         INTEGER NOT NULL REFERENCES stock_items(id),
    batch_id        INTEGER REFERENCES stock_batches(id),
    voucher_id      INTEGER REFERENCES vouchers(id),
    movement_type   TEXT NOT NULL CHECK(movement_type IN ('In','Out','Adjustment','Opening')),
    qty             REAL NOT NULL,
    rate            REAL DEFAULT 0,
    value           REAL DEFAULT 0,
    balance_qty     REAL DEFAULT 0,
    date            TEXT NOT NULL,
    created_at      TEXT DEFAULT (datetime('now'))
);

-- ── GST CONFIGURATION ─────────────────────────────────────
CREATE TABLE IF NOT EXISTS gst_rates (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    rate    REAL NOT NULL UNIQUE,
    label   TEXT NOT NULL
);

-- ── INDEXES ───────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_vouchers_date ON vouchers(date);
CREATE INDEX IF NOT EXISTS idx_vouchers_type ON vouchers(voucher_type);
CREATE INDEX IF NOT EXISTS idx_vouchers_party ON vouchers(party_id);
CREATE INDEX IF NOT EXISTS idx_ledger_entries_voucher ON ledger_entries(voucher_id);
CREATE INDEX IF NOT EXISTS idx_ledger_entries_ledger ON ledger_entries(ledger_id);
CREATE INDEX IF NOT EXISTS idx_stock_movements_item ON stock_movements(item_id);
CREATE INDEX IF NOT EXISTS idx_bill_outstanding_party ON bill_outstanding(party_id);
CREATE INDEX IF NOT EXISTS idx_stock_items_name ON stock_items(name);
CREATE INDEX IF NOT EXISTS idx_parties_type ON parties(type);
"""

# ──────────────────────────────────────────────
# Seed data for Eagle Pharmacy
# ──────────────────────────────────────────────
def seed_database(conn):
    cur = conn.cursor()

    # Company
    cur.execute("""
        INSERT OR IGNORE INTO company (id, name, gstin, pan, drug_license_no, address,
            city, state, phone, email, fy_start, currency)
        VALUES (1, 'Eagle Pharmacy', '08AAAEP1234M1Z5', 'AAAEP1234M',
            'DL-KLA-2025-00142',
            'Plot 15, Kampala Road, City Centre',
            'Kampala', 'Central', '+256-41-4234567',
            'info@eaglepharmacy.ug', '2025-04-01', 'UGX')
    """)

    # GST rates (adapted: 0%, 5%, 12%, 18% common for pharma)
    gst_rates = [(0, 'Nil (0%)'), (5, 'GST 5%'), (12, 'GST 12%'), (18, 'GST 18%')]
    cur.executemany("INSERT OR IGNORE INTO gst_rates (rate, label) VALUES (?,?)", gst_rates)

    # Account Groups (Tally-like hierarchy)
    groups = [
        # Root groups
        (1,  'Capital Account',         None, 'Liability', 1),
        (2,  'Loans (Liability)',        None, 'Liability', 2),
        (3,  'Current Liabilities',      None, 'Liability', 3),
        (4,  'Fixed Assets',             None, 'Asset',     4),
        (5,  'Investments',              None, 'Asset',     5),
        (6,  'Current Assets',           None, 'Asset',     6),
        (7,  'Income',                   None, 'Income',    7),
        (8,  'Expenses (Direct)',         None, 'Expense',   8),
        (9,  'Expenses (Indirect)',       None, 'Expense',   9),
        # Sub groups
        (10, 'Sundry Creditors',         3,    'Liability', 1),
        (11, 'Duties & Taxes',           3,    'Liability', 2),
        (12, 'Provisions',               3,    'Liability', 3),
        (13, 'Bank Accounts',            6,    'Asset',     1),
        (14, 'Cash-in-Hand',             6,    'Asset',     2),
        (15, 'Sundry Debtors',           6,    'Asset',     3),
        (16, 'Stock-in-Hand',            6,    'Asset',     4),
        (17, 'Loans & Advances (Asset)', 6,    'Asset',     5),
        (18, 'Sales Accounts',           7,    'Income',    1),
        (19, 'Other Income',             7,    'Income',    2),
        (20, 'Purchase Accounts',        8,    'Expense',   1),
        (21, 'Direct Expenses',          8,    'Expense',   2),
        (22, 'Salary Accounts',          9,    'Expense',   1),
        (23, 'Rent & Utilities',         9,    'Expense',   2),
        (24, 'Miscellaneous Expenses',   9,    'Expense',   3),
    ]
    cur.executemany("""
        INSERT OR IGNORE INTO account_groups (id, name, parent_id, nature, sequence)
        VALUES (?,?,?,?,?)
    """, groups)

    # Ledger Accounts
    ledgers = [
        # id, name, group_id, opening_balance, opening_type, is_bank, is_cash
        (1,  "Owner's Capital",          1,  1000000, 'Cr', 0, 0),
        (2,  'Retained Earnings',         1,       0, 'Cr', 0, 0),
        (3,  'Bank Loan – Stanbic',       2,  200000, 'Cr', 0, 0),
        (4,  'GST Payable (Output)',      11,      0, 'Cr', 0, 0),
        (5,  'GST Receivable (Input)',    17,      0, 'Dr', 0, 0),
        (6,  'TDS Payable',              11,      0, 'Cr', 0, 0),
        (7,  'Stanbic Bank – Current',   13, 524300, 'Dr', 1, 0),
        (8,  'MTN Mobile Money',         13,  81500, 'Dr', 1, 0),
        (9,  'Cash in Hand',             14,  50000, 'Dr', 0, 1),
        (10, 'Closing Stock – Medicines',16, 420000, 'Dr', 0, 0),
        (11, 'Sales – Retail',           18,      0, 'Cr', 0, 0),
        (12, 'Sales – Wholesale',        18,      0, 'Cr', 0, 0),
        (13, 'Sales Returns',            18,      0, 'Dr', 0, 0),
        (14, 'Purchase – Medicines',     20,      0, 'Dr', 0, 0),
        (15, 'Purchase – Consumables',   20,      0, 'Dr', 0, 0),
        (16, 'Purchase Returns',         20,      0, 'Cr', 0, 0),
        (17, 'Freight Inward',           21,      0, 'Dr', 0, 0),
        (18, 'Staff Salaries',           22,      0, 'Dr', 0, 0),
        (19, 'Pharmacist Fees',          22,      0, 'Dr', 0, 0),
        (20, 'Shop Rent',                23,      0, 'Dr', 0, 0),
        (21, 'Electricity & Water',      23,      0, 'Dr', 0, 0),
        (22, 'Sundry Expenses',          24,      0, 'Dr', 0, 0),
        (23, 'Discount Allowed',         24,      0, 'Dr', 0, 0),
        (24, 'Discount Received',        19,      0, 'Cr', 0, 0),
        (25, 'Interest Income',          19,      0, 'Cr', 0, 0),
    ]
    cur.executemany("""
        INSERT OR IGNORE INTO ledger_accounts
            (id, name, group_id, opening_balance, opening_type, is_bank, is_cash)
        VALUES (?,?,?,?,?,?,?)
    """, ledgers)

    # Stock Categories
    cats = [
        (1, 'Prescription Drugs',    None),
        (2, 'OTC Medicines',         None),
        (3, 'Antibiotics',           1),
        (4, 'Analgesics & Antipyretics', 2),
        (5, 'Antihypertensives',     1),
        (6, 'Antidiabetics',         1),
        (7, 'Vitamins & Supplements',2),
        (8, 'Surgical & Consumables',None),
        (9, 'Cosmetics & Personal Care', None),
    ]
    cur.executemany("INSERT OR IGNORE INTO stock_categories (id, name, parent_id) VALUES (?,?,?)", cats)

    # Stock Items (medicines)
    medicines = [
        # id,name,cat,hsn,barcode,manufacturer,salt,pack,unit,p_unit,conv,mrp,pur,sale,gst,sch_h,narc,rx,reorder,opening,current
        (1,'Amoxicillin 500mg',3,'30049099','8901030002551','Cipla Ltd','Amoxicillin Trihydrate 500mg','10 Tab','Tablet','Box',100,85,52,75,12,1,0,1,50,200,200),
        (2,'Paracetamol 500mg',4,'30049046','8901030003451','GlaxoSmithKline','Paracetamol IP 500mg','10 Tab','Tablet','Box',100,22,10,18,5,0,0,0,100,500,500),
        (3,'Metformin 500mg',6,'30049099','8901030004351','Sun Pharma','Metformin HCl 500mg','10 Tab','Tablet','Box',100,65,40,58,12,1,0,1,40,150,150),
        (4,'Amlodipine 5mg',5,'30049099','8901030005251','Dr Reddys','Amlodipine Besylate 5mg','10 Tab','Tablet','Box',100,72,44,65,12,1,0,1,30,120,120),
        (5,'Azithromycin 500mg',3,'30049099','8901030006151','Ranbaxy','Azithromycin 500mg','5 Tab','Strip','Box',10,180,110,162,12,1,0,1,25,80,80),
        (6,'Cetirizine 10mg',2,'30049039','8901030007051','Mankind','Cetirizine HCl 10mg','10 Tab','Tablet','Box',100,32,18,28,5,0,0,0,60,300,300),
        (7,'ORS Sachet',2,'30063000','8901030007951','Abbott','Oral Rehydration Salts','1 Sachet','Sachet','Box',50,12,6,10,0,0,0,0,100,400,400),
        (8,'Vitamin C 500mg',7,'30049099','8901030008851','Pfizer','Ascorbic Acid 500mg','10 Tab','Tablet','Box',100,45,25,40,5,0,0,0,80,350,350),
        (9,'Omeprazole 20mg',1,'30049099','8901030009751','Torrent','Omeprazole 20mg','10 Cap','Capsule','Box',100,55,32,48,12,1,0,1,35,160,160),
        (10,'Ibuprofen 400mg',4,'30049046','8901030010651','Cipla Ltd','Ibuprofen IP 400mg','10 Tab','Tablet','Box',100,35,20,30,12,0,0,0,70,250,250),
        (11,'Insulin Glargine',6,'30049099','8901030011551','Novo Nordisk','Insulin Glargine 100IU/mL','1 Vial','Vial','Box',5,2800,2000,2500,12,1,0,1,10,30,30),
        (12,'Surgical Gloves (M)',8,'40151210','8901030012451','Mediline','Latex Examination Gloves','100 Pcs','Pair','Box',100,350,200,300,18,0,0,0,20,50,50),
        (13,'Hand Sanitizer 500mL',9,'38089400','8901030013351','Dettol','Isopropyl Alcohol 70%','500 mL','Bottle','Carton',12,320,180,280,18,0,0,0,15,40,40),
        (14,'BP Monitor – Digital',8,'90189099','8901030014251','Omron','Automatic Blood Pressure Monitor','1 Unit','Unit','Unit',1,8500,6000,7800,18,0,0,0,3,8,8),
        (15,'Dexamethasone 4mg',1,'30049099','8901030015151','Pfizer','Dexamethasone 4mg/2mL','1 Inj','Ampoule','Box',10,95,55,85,12,1,0,1,15,60,60),
    ]
    cur.executemany("""
        INSERT OR IGNORE INTO stock_items
            (id,name,category_id,hsn_code,barcode,manufacturer,salt_composition,pack_size,
             unit,purchase_unit,conversion_factor,mrp,purchase_rate,sale_rate,gst_rate,
             is_schedule_h,is_narcotic,requires_prescription,reorder_level,opening_qty,current_qty)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, medicines)

    # Parties (customers & vendors) with linked ledger accounts
    # First insert ledger accounts for parties
    party_ledgers = [
        (30, 'City Hospital – Debtors',   15, 48500, 'Dr', 0, 0),
        (31, 'Nakasero Medical – Debtors', 15, 32000, 'Dr', 0, 0),
        (32, 'Mulago Pharmacy – Debtors',  15, 18750, 'Dr', 0, 0),
        (33, 'Walk-in Customers',          15, 0,     'Dr', 0, 0),
        (40, 'Kampala Pharma Dist – Cred', 10, 22800, 'Cr', 0, 0),
        (41, 'Uganda Medical Supplies – Cr',10,8250,  'Cr', 0, 0),
        (42, 'Medipharm Uganda – Cred',    10, 0,     'Cr', 0, 0),
        (43, 'PharmaCare Distributors',    10, 0,     'Cr', 0, 0),
    ]
    cur.executemany("""
        INSERT OR IGNORE INTO ledger_accounts
            (id, name, group_id, opening_balance, opening_type, is_bank, is_cash)
        VALUES (?,?,?,?,?,?,?)
    """, party_ledgers)

    parties = [
        # id,name,type,gstin,pan,drug_lic,contact,phone,email,address,city,state,credit_limit,credit_days,ledger_id
        (1,'City Hospital','Customer','08ABCCH1234C1Z5','ABCCH1234C','DL-CITY-001','Dr. Okello','+256-41-4251234','procurement@cityhospital.ug','Plot 12, Bombo Road','Kampala','Central',500000,30,30),
        (2,'Nakasero Medical Centre','Customer','08ABCNM1234N1Z6','ABCNM1234N','DL-NAK-002','Mr. Ssemanda','+256-41-4341234','orders@nakaseromedical.ug','Nakasero Hill Road','Kampala','Central',300000,30,31),
        (3,'Mulago Pharmacy Dept','Customer','08ABCMP1234M1Z7','ABCMP1234M','DL-MUL-003','Ms. Namukasa','+256-41-5401234','pharmacy@mulago.go.ug','Mulago Hill','Kampala','Central',200000,45,32),
        (4,'Walk-in Customers','Customer',None,None,None,'Retail','','','Various','Kampala','Central',0,0,33),
        (5,'Kampala Pharma Distributors','Vendor','08ABCKP1234K1Z8','ABCKP1234K','DL-KPD-004','Mr. Kato','+256-41-4561234','sales@kampalapharmadist.ug','Industrial Area, Namanve','Kampala','Central',0,15,40),
        (6,'Uganda Medical Supplies','Vendor','08ABCUM1234U1Z9','ABCUM1234U','DL-UMS-005','Ms. Birungi','+256-41-4671234','info@ugandamedical.ug','Plot 45, Jinja Road','Kampala','Central',0,30,41),
        (7,'Medipharm Uganda Ltd','Vendor','08ABCMU1234M1ZA','ABCMU1234M','DL-MED-006','Dr. Ssali','+256-41-4781234','orders@medipharm.ug','Entebbe Road','Entebbe','Central',0,21,42),
        (8,'PharmaCare Distributors','Vendor','08ABCPC1234P1ZB','ABCPC1234P','DL-PHC-007','Mr. Lubega','+256-41-4891234','supply@pharmacare.ug','Owino Market Area','Kampala','Central',0,30,43),
    ]
    cur.executemany("""
        INSERT OR IGNORE INTO parties
            (id,name,type,gstin,pan,drug_license_no,contact_person,phone,email,
             address,city,state,credit_limit,credit_days,ledger_id)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, parties)

    # Voucher sequences
    seqs = [
        ('Sales',    'SI',  0, '2025-26'),
        ('Purchase', 'PI',  0, '2025-26'),
        ('Receipt',  'RC',  0, '2025-26'),
        ('Payment',  'PV',  0, '2025-26'),
        ('Journal',  'JV',  0, '2025-26'),
        ('CreditNote','CN', 0, '2025-26'),
        ('DebitNote', 'DN', 0, '2025-26'),
    ]
    cur.executemany("""
        INSERT OR IGNORE INTO voucher_sequences (type, prefix, current_no, fy)
        VALUES (?,?,?,?)
    """, seqs)

    # Seed some realistic vouchers
    today = date.today()
    fy_start = date(2025, 4, 1)

    # === Sales Vouchers ===
    sales_data = [
        # party_id, days_ago, items: [(item_id, qty, rate, gst)]
        (1, 7,  [(1,20,75,12),(9,15,48,12),(5,10,162,12)]),
        (2, 5,  [(2,50,18,5),(6,30,28,5),(7,40,10,0)]),
        (1, 3,  [(3,25,58,12),(4,20,65,12)]),
        (3, 2,  [(8,60,40,5),(10,40,30,12),(11,3,2500,12)]),
        (4, 1,  [(2,10,20,5),(6,5,28,5)]),
        (2, 0,  [(1,15,75,12),(5,8,162,12),(13,2,280,18)]),
    ]

    for idx, (party_id, days_ago, items) in enumerate(sales_data, 1):
        vdate = (today - timedelta(days=days_ago)).isoformat()
        total_amt = sum(q*r for _,q,r,_ in items)
        total_tax = sum(q*r*g/100 for _,q,r,g in items)
        grand = total_amt + total_tax
        vno = f"SI-2025-{idx:04d}"

        cur.execute("""
            INSERT OR IGNORE INTO vouchers
                (voucher_no, voucher_type, date, party_id, narration,
                 total_amount, total_tax, grand_total, status)
            VALUES (?,?,?,?,?,?,?,?,?)
        """, (vno, 'Sales', vdate, party_id,
              f'Being sale of medicines to party', total_amt, total_tax, grand, 'Posted'))
        v_id = cur.lastrowid
        if not v_id:
            cur.execute("SELECT id FROM vouchers WHERE voucher_no=?", (vno,))
            v_id = cur.fetchone()[0]

        for seq, (item_id, qty, rate, gst_rate) in enumerate(items, 1):
            amt = qty * rate
            cgst = amt * gst_rate / 200
            sgst = cgst
            igst = 0
            cur.execute("""
                INSERT OR IGNORE INTO voucher_items
                    (voucher_id, stock_item_id, qty, unit, rate, amount,
                     gst_rate, cgst_amt, sgst_amt, igst_amt, total, sequence)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """, (v_id, item_id, qty, 'Tablet', rate, amt, gst_rate, cgst, sgst, igst, amt+cgst+sgst, seq))

        # Debtors Dr / Sales Cr / GST Cr
        party = cur.execute("SELECT ledger_id FROM parties WHERE id=?", (party_id,)).fetchone()
        if party:
            cur.execute("INSERT OR IGNORE INTO ledger_entries (voucher_id,ledger_id,entry_type,amount,date) VALUES (?,?,?,?,?)",
                       (v_id, party['ledger_id'], 'Dr', grand, vdate))
        cur.execute("INSERT OR IGNORE INTO ledger_entries (voucher_id,ledger_id,entry_type,amount,date) VALUES (?,?,?,?,?)",
                   (v_id, 11, 'Cr', total_amt, vdate))
        cur.execute("INSERT OR IGNORE INTO ledger_entries (voucher_id,ledger_id,entry_type,amount,date) VALUES (?,?,?,?,?)",
                   (v_id, 4, 'Cr', total_tax, vdate))

        # Bill outstanding
        due = (date.fromisoformat(vdate) + timedelta(days=30)).isoformat()
        cur.execute("""
            INSERT OR IGNORE INTO bill_outstanding
                (voucher_id, party_id, bill_date, due_date, original_amount, settled_amount, balance, status)
            VALUES (?,?,?,?,?,0,?,?)
        """, (v_id, party_id, vdate, due, grand, grand, 'Open' if idx > 2 else 'Closed'))

        # Update sequence
        cur.execute("UPDATE voucher_sequences SET current_no=? WHERE type='Sales'", (idx,))

    # === Purchase Vouchers ===
    pur_data = [
        (5, 10, [(1,500,52,12),(9,300,32,12)]),
        (6, 8,  [(2,1000,10,5),(7,500,6,0)]),
        (7, 5,  [(3,400,40,12),(4,300,44,12)]),
        (5, 2,  [(5,200,110,12),(11,10,2000,12)]),
    ]
    for idx, (party_id, days_ago, items) in enumerate(pur_data, 1):
        vdate = (today - timedelta(days=days_ago)).isoformat()
        total_amt = sum(q*r for _,q,r,_ in items)
        total_tax = sum(q*r*g/100 for _,q,r,g in items)
        grand = total_amt + total_tax
        vno = f"PI-2025-{idx:04d}"

        cur.execute("""
            INSERT OR IGNORE INTO vouchers
                (voucher_no, voucher_type, date, party_id, narration,
                 total_amount, total_tax, grand_total, status)
            VALUES (?,?,?,?,?,?,?,?,?)
        """, (vno, 'Purchase', vdate, party_id, 'Being purchase of medicines', total_amt, total_tax, grand, 'Posted'))
        v_id = cur.lastrowid
        if not v_id:
            cur.execute("SELECT id FROM vouchers WHERE voucher_no=?", (vno,))
            v_id = cur.fetchone()[0]

        party = cur.execute("SELECT ledger_id FROM parties WHERE id=?", (party_id,)).fetchone()
        if party:
            cur.execute("INSERT OR IGNORE INTO ledger_entries (voucher_id,ledger_id,entry_type,amount,date) VALUES (?,?,?,?,?)",
                       (v_id, party['ledger_id'], 'Cr', grand, vdate))
        cur.execute("INSERT OR IGNORE INTO ledger_entries (voucher_id,ledger_id,entry_type,amount,date) VALUES (?,?,?,?,?)",
                   (v_id, 14, 'Dr', total_amt, vdate))
        cur.execute("INSERT OR IGNORE INTO ledger_entries (voucher_id,ledger_id,entry_type,amount,date) VALUES (?,?,?,?,?)",
                   (v_id, 5, 'Dr', total_tax, vdate))

        cur.execute("UPDATE voucher_sequences SET current_no=? WHERE type='Purchase'", (idx,))

    # === Receipt Vouchers ===
    cur.execute("""
        INSERT OR IGNORE INTO vouchers
            (voucher_no, voucher_type, date, party_id, narration, total_amount, grand_total, status)
        VALUES ('RC-2025-0001',?,?,1,'Being receipt from City Hospital',48500,48500,'Posted')
    """, ('Receipt', (today - timedelta(days=4)).isoformat()))
    rc_id = cur.lastrowid or cur.execute("SELECT id FROM vouchers WHERE voucher_no='RC-2025-0001'").fetchone()[0]
    cur.execute("INSERT OR IGNORE INTO ledger_entries (voucher_id,ledger_id,entry_type,amount,date) VALUES (?,?,?,?,?)",
               (rc_id, 7, 'Dr', 48500, (today - timedelta(days=4)).isoformat()))
    cur.execute("INSERT OR IGNORE INTO ledger_entries (voucher_id,ledger_id,entry_type,amount,date) VALUES (?,?,?,?,?)",
               (rc_id, 30, 'Cr', 48500, (today - timedelta(days=4)).isoformat()))
    cur.execute("UPDATE voucher_sequences SET current_no=1 WHERE type='Receipt'")

    # === Payment Voucher ===
    cur.execute("""
        INSERT OR IGNORE INTO vouchers
            (voucher_no, voucher_type, date, party_id, narration, total_amount, grand_total, status)
        VALUES ('PV-2025-0001',?,?,5,'Being payment to Kampala Pharma Dist',22800,22800,'Posted')
    """, ('Payment', (today - timedelta(days=3)).isoformat()))
    pv_id = cur.lastrowid or cur.execute("SELECT id FROM vouchers WHERE voucher_no='PV-2025-0001'").fetchone()[0]
    cur.execute("INSERT OR IGNORE INTO ledger_entries (voucher_id,ledger_id,entry_type,amount,date) VALUES (?,?,?,?,?)",
               (pv_id, 40, 'Dr', 22800, (today - timedelta(days=3)).isoformat()))
    cur.execute("INSERT OR IGNORE INTO ledger_entries (voucher_id,ledger_id,entry_type,amount,date) VALUES (?,?,?,?,?)",
               (pv_id, 7, 'Cr', 22800, (today - timedelta(days=3)).isoformat()))
    cur.execute("UPDATE voucher_sequences SET current_no=1 WHERE type='Payment'")

    conn.commit()
    print("✅ Eagle Pharmacy database seeded successfully.")


def init_db():
    conn = get_db()
    cur = conn.cursor()
    # Execute schema
    cur.executescript(SCHEMA)
    conn.commit()

    # Check if already seeded
    row = cur.execute("SELECT COUNT(*) as c FROM vouchers").fetchone()
    if row['c'] == 0:
        seed_database(conn)
    else:
        print("ℹ️  Database already seeded — skipping.")

    conn.close()


if __name__ == '__main__':
    init_db()
    print(f"Database ready at: {DB_PATH}")
