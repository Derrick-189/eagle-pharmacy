"""
Eagle Pharmacy — Full-Stack Backend (Flask + SQLite3)
API Routes for all 13 modules
"""
from flask import Flask, request, jsonify, send_from_directory, g
from flask_cors import CORS
import sqlite3
import os
import json
from datetime import datetime, date, timedelta
from database import DB_PATH, get_db, init_db

app = Flask(__name__, static_folder='public', static_url_path='')
CORS(app)

# ─── DB per-request ──────────────────────────────────────────────────────────
def db():
    if 'db' not in g:
        g.db = get_db()
    return g.db

@app.teardown_appcontext
def close_db(e=None):
    conn = g.pop('db', None)
    if conn:
        conn.close()

def rows_to_list(rows):
    return [dict(r) for r in rows]

def next_voucher_no(conn, vtype):
    cur = conn.cursor()
    row = cur.execute("SELECT prefix, current_no FROM voucher_sequences WHERE type=?", (vtype,)).fetchone()
    if not row:
        return f"{vtype[:2].upper()}-XXXX-0001"
    new_no = row['current_no'] + 1
    cur.execute("UPDATE voucher_sequences SET current_no=? WHERE type=?", (new_no, vtype))
    return f"{row['prefix']}-2025-{new_no:04d}"

# ─── ROOT ────────────────────────────────────────────────────────────────────
@app.route('/')
def index():
    return send_from_directory('public', 'index.html')

# ─── HEALTH ──────────────────────────────────────────────────────────────────
@app.route('/api/health')
def health():
    return jsonify({"status": "ok", "service": "Eagle Pharmacy ERP", "version": "1.0.0"})

# ══════════════════════════════════════════════════════════════════════════════
# MODULE 1: DASHBOARD
# ══════════════════════════════════════════════════════════════════════════════
@app.route('/api/dashboard')
def dashboard():
    conn = db()
    today = date.today().isoformat()
    month_start = date.today().replace(day=1).isoformat()

    # KPI: Sales MTD
    sales_mtd = conn.execute("""
        SELECT COALESCE(SUM(grand_total),0) as total, COUNT(*) as count
        FROM vouchers
        WHERE voucher_type='Sales' AND date >= ? AND status='Posted'
    """, (month_start,)).fetchone()

    # KPI: Purchase MTD
    pur_mtd = conn.execute("""
        SELECT COALESCE(SUM(grand_total),0) as total, COUNT(*) as count
        FROM vouchers
        WHERE voucher_type='Purchase' AND date >= ? AND status='Posted'
    """, (month_start,)).fetchone()

    # KPI: Receivables (open debtors)
    recv = conn.execute("""
        SELECT COALESCE(SUM(balance),0) as total, COUNT(*) as count
        FROM bill_outstanding bo
        JOIN vouchers v ON bo.voucher_id = v.id
        WHERE v.voucher_type='Sales' AND bo.status != 'Closed'
    """).fetchone()

    # KPI: Payables (open creditors)
    payables = conn.execute("""
        SELECT COALESCE(SUM(balance),0) as total, COUNT(*) as count
        FROM bill_outstanding bo
        JOIN vouchers v ON bo.voucher_id = v.id
        WHERE v.voucher_type='Purchase' AND bo.status != 'Closed'
    """).fetchone()

    # Monthly trend (last 6 months)
    monthly = []
    for i in range(5, -1, -1):
        d = date.today().replace(day=1) - timedelta(days=i * 30)
        m_start = d.replace(day=1).isoformat()
        import calendar
        last_day = calendar.monthrange(d.year, d.month)[1]
        m_end = d.replace(day=last_day).isoformat()
        row = conn.execute("""
            SELECT
                COALESCE(SUM(CASE WHEN voucher_type='Sales' THEN grand_total ELSE 0 END),0) as sales,
                COALESCE(SUM(CASE WHEN voucher_type='Purchase' THEN grand_total ELSE 0 END),0) as purchase
            FROM vouchers
            WHERE date BETWEEN ? AND ? AND status='Posted'
        """, (m_start, m_end)).fetchone()
        monthly.append({
            "month": d.strftime('%b'),
            "sales": round(row['sales']),
            "purchase": round(row['purchase'])
        })

    # Recent vouchers (last 8)
    recent = conn.execute("""
        SELECT v.voucher_no, v.voucher_type, v.date, v.grand_total, v.status,
               p.name as party_name
        FROM vouchers v
        LEFT JOIN parties p ON v.party_id = p.id
        ORDER BY v.date DESC, v.id DESC LIMIT 8
    """).fetchall()

    # Outstanding summary
    outstanding = conn.execute("""
        SELECT p.name as party, v.voucher_type as type, bo.balance, bo.due_date,
               julianday('now') - julianday(bo.due_date) as overdue_days
        FROM bill_outstanding bo
        JOIN vouchers v ON bo.voucher_id = v.id
        JOIN parties p ON bo.party_id = p.id
        WHERE bo.status != 'Closed'
        ORDER BY overdue_days DESC LIMIT 8
    """).fetchall()

    # Low stock alerts
    low_stock = conn.execute("""
        SELECT name, current_qty, reorder_level, unit
        FROM stock_items
        WHERE current_qty <= reorder_level AND is_active=1
        ORDER BY current_qty ASC LIMIT 5
    """).fetchall()

    # Expiring batches (within 90 days)
    expiring = conn.execute("""
        SELECT si.name, sb.batch_no, sb.exp_date, sb.qty
        FROM stock_batches sb
        JOIN stock_items si ON sb.item_id = si.id
        WHERE sb.exp_date <= date('now', '+90 days') AND sb.qty > 0
        ORDER BY sb.exp_date ASC LIMIT 5
    """).fetchall()

    return jsonify({
        "kpis": {
            "sales_mtd": {"total": round(sales_mtd['total']), "count": sales_mtd['count']},
            "purchase_mtd": {"total": round(pur_mtd['total']), "count": pur_mtd['count']},
            "receivables": {"total": round(recv['total']), "count": recv['count']},
            "payables": {"total": round(payables['total']), "count": payables['count']},
        },
        "monthly_trend": monthly,
        "recent_vouchers": rows_to_list(recent),
        "outstanding": rows_to_list(outstanding),
        "low_stock_alerts": rows_to_list(low_stock),
        "expiring_batches": rows_to_list(expiring),
    })

# ══════════════════════════════════════════════════════════════════════════════
# MODULE 2: VOUCHERS
# ══════════════════════════════════════════════════════════════════════════════
@app.route('/api/vouchers', methods=['GET'])
def list_vouchers():
    conn = db()
    vtype  = request.args.get('type', '')
    search = request.args.get('search', '')
    status = request.args.get('status', '')
    from_d = request.args.get('from_date', '')
    to_d   = request.args.get('to_date', '')
    page   = int(request.args.get('page', 1))
    limit  = int(request.args.get('limit', 20))
    offset = (page - 1) * limit

    where, params = [], []
    if vtype:
        where.append("v.voucher_type=?"); params.append(vtype)
    if status:
        where.append("v.status=?"); params.append(status)
    if from_d:
        where.append("v.date >= ?"); params.append(from_d)
    if to_d:
        where.append("v.date <= ?"); params.append(to_d)
    if search:
        where.append("(v.voucher_no LIKE ? OR p.name LIKE ? OR v.narration LIKE ?)")
        params += [f'%{search}%', f'%{search}%', f'%{search}%']

    w = "WHERE " + " AND ".join(where) if where else ""
    total = conn.execute(f"SELECT COUNT(*) as c FROM vouchers v LEFT JOIN parties p ON v.party_id=p.id {w}", params).fetchone()['c']
    rows = conn.execute(f"""
        SELECT v.*, p.name as party_name
        FROM vouchers v
        LEFT JOIN parties p ON v.party_id = p.id
        {w}
        ORDER BY v.date DESC, v.id DESC LIMIT ? OFFSET ?
    """, params + [limit, offset]).fetchall()

    return jsonify({
        "vouchers": rows_to_list(rows),
        "total": total, "page": page, "limit": limit,
        "pages": (total + limit - 1) // limit
    })

@app.route('/api/vouchers/<int:vid>', methods=['GET'])
def get_voucher(vid):
    conn = db()
    v = conn.execute("SELECT v.*, p.name as party_name FROM vouchers v LEFT JOIN parties p ON v.party_id=p.id WHERE v.id=?", (vid,)).fetchone()
    if not v:
        return jsonify({"error": "Not found"}), 404
    items = conn.execute("""
        SELECT vi.*, si.name as item_name, si.hsn_code
        FROM voucher_items vi
        LEFT JOIN stock_items si ON vi.stock_item_id = si.id
        WHERE vi.voucher_id=? ORDER BY vi.sequence
    """, (vid,)).fetchall()
    entries = conn.execute("""
        SELECT le.*, la.name as ledger_name
        FROM ledger_entries le
        JOIN ledger_accounts la ON le.ledger_id = la.id
        WHERE le.voucher_id=?
    """, (vid,)).fetchall()
    return jsonify({
        "voucher": dict(v),
        "items": rows_to_list(items),
        "ledger_entries": rows_to_list(entries)
    })

def _save_voucher(conn, data, vid=None):
    """Shared create/update for all voucher types"""
    cur = conn.cursor()
    vtype       = data['voucher_type']
    vdate       = data['date']
    party_id    = data.get('party_id')
    narration   = data.get('narration', '')
    ref_no      = data.get('ref_no', '')
    items       = data.get('items', [])
    status      = data.get('status', 'Posted')

    total_amt   = sum(i.get('amount', 0) for i in items)
    total_tax   = sum(i.get('cgst_amt', 0) + i.get('sgst_amt', 0) + i.get('igst_amt', 0) for i in items)
    grand_total = data.get('grand_total', total_amt + total_tax)

    if vid:
        cur.execute("UPDATE vouchers SET voucher_type=?,date=?,party_id=?,narration=?,ref_no=?,total_amount=?,total_tax=?,grand_total=?,status=?,updated_at=datetime('now') WHERE id=?",
                   (vtype, vdate, party_id, narration, ref_no, total_amt, total_tax, grand_total, status, vid))
        cur.execute("DELETE FROM voucher_items WHERE voucher_id=?", (vid,))
        cur.execute("DELETE FROM ledger_entries WHERE voucher_id=?", (vid,))
    else:
        vno = next_voucher_no(conn, vtype)
        cur.execute("INSERT INTO vouchers (voucher_no,voucher_type,date,party_id,narration,ref_no,total_amount,total_tax,grand_total,status) VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (vno, vtype, vdate, party_id, narration, ref_no, total_amt, total_tax, grand_total, status))
        vid = cur.lastrowid
        # Create bill outstanding for Sales/Purchase
        if vtype in ('Sales', 'Purchase') and party_id and status == 'Posted':
            due = (date.fromisoformat(vdate) + timedelta(days=30)).isoformat()
            cur.execute("INSERT INTO bill_outstanding (voucher_id,party_id,bill_date,due_date,original_amount,balance,status) VALUES (?,?,?,?,?,?,'Open')",
                       (vid, party_id, vdate, due, grand_total, grand_total))

    # Line items
    for seq, item in enumerate(items, 1):
        cur.execute("""
            INSERT INTO voucher_items
                (voucher_id,stock_item_id,batch_id,description,hsn_code,qty,unit,rate,
                 discount_pct,discount_amt,amount,gst_rate,cgst_amt,sgst_amt,igst_amt,total,sequence)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (vid, item.get('stock_item_id'), item.get('batch_id'),
              item.get('description', ''), item.get('hsn_code', ''),
              item.get('qty', 1), item.get('unit', 'Tab'),
              item.get('rate', 0), item.get('discount_pct', 0), item.get('discount_amt', 0),
              item.get('amount', 0), item.get('gst_rate', 0),
              item.get('cgst_amt', 0), item.get('sgst_amt', 0), item.get('igst_amt', 0),
              item.get('total', 0), seq))
        # Stock movement
        if item.get('stock_item_id') and status == 'Posted':
            direction = 'Out' if vtype == 'Sales' else 'In'
            cur.execute("""
                INSERT INTO stock_movements (item_id,batch_id,voucher_id,movement_type,qty,rate,value,date)
                VALUES (?,?,?,?,?,?,?,?)
            """, (item['stock_item_id'], item.get('batch_id'), vid, direction,
                  item.get('qty', 0), item.get('rate', 0),
                  item.get('amount', 0), vdate))
            # Update stock qty
            sign = -1 if direction == 'Out' else 1
            cur.execute("UPDATE stock_items SET current_qty = current_qty + ?, updated_at=datetime('now') WHERE id=?",
                       (sign * item.get('qty', 0), item['stock_item_id']))

    # Auto ledger entries from front-end or defaults
    ledger_entries = data.get('ledger_entries', [])
    for le in ledger_entries:
        cur.execute("INSERT INTO ledger_entries (voucher_id,ledger_id,entry_type,amount,narration,date) VALUES (?,?,?,?,?,?)",
                   (vid, le['ledger_id'], le['entry_type'], le['amount'], le.get('narration', ''), vdate))

    conn.commit()
    return vid

@app.route('/api/vouchers', methods=['POST'])
def create_voucher():
    data = request.json
    if not data:
        return jsonify({"error": "No data"}), 400
    try:
        vid = _save_voucher(db(), data)
        return jsonify({"success": True, "id": vid}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/vouchers/<int:vid>', methods=['PUT'])
def update_voucher(vid):
    data = request.json
    try:
        _save_voucher(db(), data, vid=vid)
        return jsonify({"success": True, "id": vid})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/vouchers/<int:vid>/cancel', methods=['POST'])
def cancel_voucher(vid):
    conn = db()
    conn.execute("UPDATE vouchers SET status='Cancelled',updated_at=datetime('now') WHERE id=?", (vid,))
    conn.commit()
    return jsonify({"success": True})

@app.route('/api/vouchers/next-number/<vtype>')
def next_voucher_number(vtype):
    conn = db()
    row = conn.execute("SELECT prefix, current_no FROM voucher_sequences WHERE type=?", (vtype,)).fetchone()
    if not row:
        return jsonify({"voucher_no": f"{vtype[:2].upper()}-2025-0001"})
    return jsonify({"voucher_no": f"{row['prefix']}-2025-{row['current_no']+1:04d}"})

# ══════════════════════════════════════════════════════════════════════════════
# MODULE 3: LEDGER ACCOUNTS
# ══════════════════════════════════════════════════════════════════════════════
@app.route('/api/ledger-accounts', methods=['GET'])
def list_ledgers():
    conn = db()
    search = request.args.get('search', '')
    group_id = request.args.get('group_id', '')
    where, params = [], []
    if search:
        where.append("la.name LIKE ?"); params.append(f'%{search}%')
    if group_id:
        where.append("la.group_id=?"); params.append(group_id)
    w = "WHERE " + " AND ".join(where) if where else ""
    rows = conn.execute(f"""
        SELECT la.*,
               ag.name as group_name, ag.nature,
               COALESCE(SUM(CASE WHEN le.entry_type='Dr' THEN le.amount ELSE -le.amount END),0) as txn_balance
        FROM ledger_accounts la
        LEFT JOIN account_groups ag ON la.group_id = ag.id
        LEFT JOIN ledger_entries le ON la.id = le.ledger_id
        {w}
        GROUP BY la.id
        ORDER BY ag.nature, la.name
    """, params).fetchall()
    return jsonify({"accounts": rows_to_list(rows)})

@app.route('/api/ledger-accounts/<int:lid>', methods=['GET'])
def get_ledger(lid):
    conn = db()
    la = conn.execute("SELECT la.*, ag.name as group_name, ag.nature FROM ledger_accounts la LEFT JOIN account_groups ag ON la.group_id=ag.id WHERE la.id=?", (lid,)).fetchone()
    if not la:
        return jsonify({"error": "Not found"}), 404
    entries = conn.execute("""
        SELECT le.*, v.voucher_no, v.voucher_type, v.date,
               CASE WHEN v.party_id IS NOT NULL THEN p.name ELSE v.narration END as description
        FROM ledger_entries le
        JOIN vouchers v ON le.voucher_id = v.id
        LEFT JOIN parties p ON v.party_id = p.id
        WHERE le.ledger_id=?
        ORDER BY le.date DESC, le.id DESC
    """, (lid,)).fetchall()

    # Running balance
    opening = la['opening_balance'] if la['opening_type'] == 'Dr' else -la['opening_balance']
    running = opening
    result = []
    for e in reversed(entries):
        r = dict(e)
        if r['entry_type'] == 'Dr':
            running += r['amount']
        else:
            running -= r['amount']
        r['running_balance'] = round(running, 2)
        result.append(r)
    result.reverse()

    return jsonify({
        "account": dict(la),
        "entries": result,
        "closing_balance": round(running, 2),
        "opening_balance": opening
    })

@app.route('/api/ledger-accounts', methods=['POST'])
def create_ledger():
    data = request.json
    conn = db()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO ledger_accounts (name, group_id, opening_balance, opening_type, is_bank, is_cash,
                bank_name, account_no, ifsc, gst_applicable)
            VALUES (?,?,?,?,?,?,?,?,?,?)
        """, (data['name'], data['group_id'], data.get('opening_balance', 0),
              data.get('opening_type', 'Dr'), data.get('is_bank', 0), data.get('is_cash', 0),
              data.get('bank_name'), data.get('account_no'), data.get('ifsc'),
              data.get('gst_applicable', 0)))
        conn.commit()
        return jsonify({"success": True, "id": cur.lastrowid}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route('/api/ledger-accounts/<int:lid>', methods=['PUT'])
def update_ledger(lid):
    data = request.json
    conn = db()
    conn.execute("""
        UPDATE ledger_accounts SET name=?,group_id=?,opening_balance=?,opening_type=?,
            is_bank=?,is_cash=?,bank_name=?,account_no=?,ifsc=?,updated_at=datetime('now')
        WHERE id=?
    """, (data['name'], data['group_id'], data.get('opening_balance', 0),
          data.get('opening_type', 'Dr'), data.get('is_bank', 0), data.get('is_cash', 0),
          data.get('bank_name'), data.get('account_no'), data.get('ifsc'), lid))
    conn.commit()
    return jsonify({"success": True})

# ══════════════════════════════════════════════════════════════════════════════
# MODULE 4: ACCOUNT GROUPS
# ══════════════════════════════════════════════════════════════════════════════
@app.route('/api/account-groups', methods=['GET'])
def list_groups():
    conn = db()
    rows = conn.execute("""
        SELECT ag.*, p.name as parent_name,
               (SELECT COUNT(*) FROM ledger_accounts WHERE group_id=ag.id) as ledger_count,
               (SELECT COALESCE(SUM(CASE WHEN le.entry_type='Dr' THEN le.amount ELSE -le.amount END),0)
                FROM ledger_entries le
                JOIN ledger_accounts la ON le.ledger_id=la.id
                WHERE la.group_id=ag.id) as balance
        FROM account_groups ag
        LEFT JOIN account_groups p ON ag.parent_id = p.id
        ORDER BY ag.nature, ag.sequence, ag.name
    """).fetchall()
    return jsonify({"groups": rows_to_list(rows)})

@app.route('/api/account-groups', methods=['POST'])
def create_group():
    data = request.json
    conn = db()
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO account_groups (name, parent_id, nature, sequence) VALUES (?,?,?,?)",
                   (data['name'], data.get('parent_id'), data['nature'], data.get('sequence', 0)))
        conn.commit()
        return jsonify({"success": True, "id": cur.lastrowid}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 400

# ══════════════════════════════════════════════════════════════════════════════
# MODULE 5: STOCK ITEMS
# ══════════════════════════════════════════════════════════════════════════════
@app.route('/api/stock-items', methods=['GET'])
def list_stock():
    conn = db()
    search   = request.args.get('search', '')
    cat_id   = request.args.get('category_id', '')
    low_only = request.args.get('low_stock', '')
    page     = int(request.args.get('page', 1))
    limit    = int(request.args.get('limit', 30))
    offset   = (page - 1) * limit

    where, params = ["si.is_active=1"], []
    if search:
        where.append("(si.name LIKE ? OR si.salt_composition LIKE ? OR si.barcode LIKE ? OR si.hsn_code LIKE ?)")
        params += [f'%{search}%'] * 4
    if cat_id:
        where.append("si.category_id=?"); params.append(cat_id)
    if low_only:
        where.append("si.current_qty <= si.reorder_level")

    w = "WHERE " + " AND ".join(where)
    total = conn.execute(f"SELECT COUNT(*) as c FROM stock_items si {w}", params).fetchone()['c']
    rows = conn.execute(f"""
        SELECT si.*, sc.name as category_name,
               si.current_qty * si.purchase_rate as stock_value,
               CASE WHEN si.current_qty <= si.reorder_level THEN 'Low'
                    WHEN si.current_qty = 0 THEN 'Out'
                    ELSE 'Normal' END as stock_status
        FROM stock_items si
        LEFT JOIN stock_categories sc ON si.category_id = sc.id
        {w}
        ORDER BY si.name
        LIMIT ? OFFSET ?
    """, params + [limit, offset]).fetchall()

    return jsonify({"items": rows_to_list(rows), "total": total, "page": page})

@app.route('/api/stock-items/<int:iid>', methods=['GET'])
def get_stock_item(iid):
    conn = db()
    item = conn.execute("""
        SELECT si.*, sc.name as category_name FROM stock_items si
        LEFT JOIN stock_categories sc ON si.category_id=sc.id WHERE si.id=?
    """, (iid,)).fetchone()
    if not item:
        return jsonify({"error": "Not found"}), 404
    batches = conn.execute("SELECT * FROM stock_batches WHERE item_id=? AND qty>0 ORDER BY exp_date", (iid,)).fetchall()
    movements = conn.execute("""
        SELECT sm.*, v.voucher_no, v.voucher_type
        FROM stock_movements sm
        LEFT JOIN vouchers v ON sm.voucher_id=v.id
        WHERE sm.item_id=? ORDER BY sm.date DESC, sm.id DESC LIMIT 20
    """, (iid,)).fetchall()
    return jsonify({
        "item": dict(item),
        "batches": rows_to_list(batches),
        "movements": rows_to_list(movements)
    })

@app.route('/api/stock-items', methods=['POST'])
def create_stock_item():
    data = request.json
    conn = db()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO stock_items
                (name,category_id,hsn_code,barcode,manufacturer,salt_composition,pack_size,
                 unit,purchase_unit,conversion_factor,mrp,purchase_rate,sale_rate,gst_rate,
                 is_schedule_h,is_narcotic,requires_prescription,reorder_level,opening_qty,current_qty)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (data['name'], data.get('category_id'), data.get('hsn_code'), data.get('barcode'),
              data.get('manufacturer'), data.get('salt_composition'), data.get('pack_size'),
              data.get('unit', 'Tab'), data.get('purchase_unit', 'Box'),
              data.get('conversion_factor', 10), data.get('mrp', 0),
              data.get('purchase_rate', 0), data.get('sale_rate', 0),
              data.get('gst_rate', 12), data.get('is_schedule_h', 0),
              data.get('is_narcotic', 0), data.get('requires_prescription', 0),
              data.get('reorder_level', 10), data.get('opening_qty', 0),
              data.get('opening_qty', 0)))
        conn.commit()
        return jsonify({"success": True, "id": cur.lastrowid}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route('/api/stock-items/<int:iid>', methods=['PUT'])
def update_stock_item(iid):
    data = request.json
    conn = db()
    conn.execute("""
        UPDATE stock_items SET name=?,category_id=?,hsn_code=?,manufacturer=?,salt_composition=?,
            pack_size=?,unit=?,mrp=?,purchase_rate=?,sale_rate=?,gst_rate=?,
            is_schedule_h=?,requires_prescription=?,reorder_level=?,updated_at=datetime('now')
        WHERE id=?
    """, (data['name'], data.get('category_id'), data.get('hsn_code'), data.get('manufacturer'),
          data.get('salt_composition'), data.get('pack_size'), data.get('unit', 'Tab'),
          data.get('mrp', 0), data.get('purchase_rate', 0), data.get('sale_rate', 0),
          data.get('gst_rate', 12), data.get('is_schedule_h', 0),
          data.get('requires_prescription', 0), data.get('reorder_level', 10), iid))
    conn.commit()
    return jsonify({"success": True})

@app.route('/api/stock-categories')
def list_stock_categories():
    conn = db()
    return jsonify({"categories": rows_to_list(conn.execute("SELECT * FROM stock_categories ORDER BY name").fetchall())})

# ══════════════════════════════════════════════════════════════════════════════
# MODULE 6: PARTIES
# ══════════════════════════════════════════════════════════════════════════════
@app.route('/api/parties', methods=['GET'])
def list_parties():
    conn = db()
    ptype  = request.args.get('type', '')
    search = request.args.get('search', '')
    where, params = ["p.is_active=1"], []
    if ptype:
        where.append("(p.type=? OR p.type='Both')"); params.append(ptype)
    if search:
        where.append("(p.name LIKE ? OR p.gstin LIKE ? OR p.phone LIKE ?)"); params += [f'%{search}%']*3
    w = "WHERE " + " AND ".join(where)
    rows = conn.execute(f"""
        SELECT p.*,
               (SELECT COALESCE(SUM(balance),0) FROM bill_outstanding WHERE party_id=p.id AND status!='Closed') as outstanding
        FROM parties p
        {w}
        ORDER BY p.name
    """, params).fetchall()
    return jsonify({"parties": rows_to_list(rows)})

@app.route('/api/parties/<int:pid>', methods=['GET'])
def get_party(pid):
    conn = db()
    party = conn.execute("SELECT * FROM parties WHERE id=?", (pid,)).fetchone()
    if not party:
        return jsonify({"error": "Not found"}), 404
    recent = conn.execute("""
        SELECT v.voucher_no, v.voucher_type, v.date, v.grand_total, v.status
        FROM vouchers v WHERE v.party_id=? ORDER BY v.date DESC LIMIT 10
    """, (pid,)).fetchall()
    outstanding = conn.execute("""
        SELECT bo.*, v.voucher_no, v.voucher_type
        FROM bill_outstanding bo
        JOIN vouchers v ON bo.voucher_id=v.id
        WHERE bo.party_id=? AND bo.status!='Closed'
    """, (pid,)).fetchall()
    return jsonify({
        "party": dict(party),
        "recent_vouchers": rows_to_list(recent),
        "outstanding": rows_to_list(outstanding)
    })

@app.route('/api/parties', methods=['POST'])
def create_party():
    data = request.json
    conn = db()
    try:
        cur = conn.cursor()
        # Auto-create ledger
        group_id = 15 if data.get('type') in ('Customer','Both') else 10  # Debtors / Creditors
        cur.execute("INSERT INTO ledger_accounts (name, group_id, opening_balance, opening_type) VALUES (?,?,?,?)",
                   (data['name'] + (' – Debtors' if data.get('type') == 'Customer' else ' – Creditors'),
                    group_id, data.get('opening_balance', 0), data.get('opening_type', 'Dr')))
        ledger_id = cur.lastrowid
        cur.execute("""
            INSERT INTO parties (name,type,gstin,pan,drug_license_no,contact_person,phone,email,
                address,city,state,credit_limit,credit_days,ledger_id)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (data['name'], data.get('type', 'Customer'), data.get('gstin'), data.get('pan'),
              data.get('drug_license_no'), data.get('contact_person'), data.get('phone'),
              data.get('email'), data.get('address'), data.get('city'), data.get('state'),
              data.get('credit_limit', 0), data.get('credit_days', 30), ledger_id))
        conn.commit()
        return jsonify({"success": True, "id": cur.lastrowid, "ledger_id": ledger_id}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route('/api/parties/<int:pid>', methods=['PUT'])
def update_party(pid):
    data = request.json
    conn = db()
    conn.execute("""
        UPDATE parties SET name=?,type=?,gstin=?,pan=?,drug_license_no=?,contact_person=?,
            phone=?,email=?,address=?,city=?,state=?,credit_limit=?,credit_days=?,updated_at=datetime('now')
        WHERE id=?
    """, (data['name'], data.get('type'), data.get('gstin'), data.get('pan'),
          data.get('drug_license_no'), data.get('contact_person'), data.get('phone'),
          data.get('email'), data.get('address'), data.get('city'), data.get('state'),
          data.get('credit_limit', 0), data.get('credit_days', 30), pid))
    conn.commit()
    return jsonify({"success": True})

# ══════════════════════════════════════════════════════════════════════════════
# MODULE 7-10: SALES, PURCHASE, RECEIPT, PAYMENT (use /api/vouchers with type)
# ══════════════════════════════════════════════════════════════════════════════
# These reuse the voucher CRUD above; type-specific routes for convenience:

@app.route('/api/sales', methods=['GET'])
def list_sales():
    request.args = {**request.args, 'type': 'Sales'}
    return list_vouchers()

@app.route('/api/purchases', methods=['GET'])
def list_purchases():
    request.args = {**request.args, 'type': 'Purchase'}
    return list_vouchers()

# Outstanding bills for receipt/payment allocation
@app.route('/api/outstanding/<int:party_id>')
def get_outstanding(party_id):
    conn = db()
    vtype = request.args.get('type', 'Sales')  # Sales=receivable, Purchase=payable
    rows = conn.execute("""
        SELECT bo.*, v.voucher_no, v.date as voucher_date
        FROM bill_outstanding bo
        JOIN vouchers v ON bo.voucher_id=v.id
        WHERE bo.party_id=? AND v.voucher_type=? AND bo.status!='Closed'
        ORDER BY bo.due_date
    """, (party_id, vtype)).fetchall()
    return jsonify({"bills": rows_to_list(rows)})

# ══════════════════════════════════════════════════════════════════════════════
# MODULE 11: BALANCE SHEET
# ══════════════════════════════════════════════════════════════════════════════
@app.route('/api/reports/balance-sheet')
def balance_sheet():
    conn = db()
    as_of = request.args.get('date', date.today().isoformat())

    def group_balance(nature):
        rows = conn.execute("""
            SELECT ag.id, ag.name, ag.parent_id,
                   COALESCE(SUM(
                       CASE WHEN la.opening_type='Dr' THEN la.opening_balance ELSE -la.opening_balance END
                       + COALESCE((
                           SELECT SUM(CASE WHEN le.entry_type='Dr' THEN le.amount ELSE -le.amount END)
                           FROM ledger_entries le
                           WHERE le.ledger_id=la.id AND le.date <= ?
                       ),0)
                   ),0) as balance,
                   GROUP_CONCAT(la.name || ':' || ROUND(
                       CASE WHEN la.opening_type='Dr' THEN la.opening_balance ELSE -la.opening_balance END
                       + COALESCE((SELECT SUM(CASE WHEN le.entry_type='Dr' THEN le.amount ELSE -le.amount END)
                                   FROM ledger_entries le WHERE le.ledger_id=la.id AND le.date<=?),0)
                   ,2), '|') as ledgers
            FROM account_groups ag
            LEFT JOIN ledger_accounts la ON la.group_id=ag.id
            WHERE ag.nature=? AND ag.parent_id IS NOT NULL
            GROUP BY ag.id
            ORDER BY ag.sequence, ag.name
        """, (as_of, as_of, nature)).fetchall()
        return rows_to_list(rows)

    assets      = group_balance('Asset')
    liabilities = group_balance('Liability')

    total_assets = sum(r['balance'] for r in assets)
    total_liabs  = sum(r['balance'] for r in liabilities)

    # Net Profit from P&L
    income = conn.execute("""
        SELECT COALESCE(SUM(CASE WHEN le.entry_type='Cr' THEN le.amount ELSE -le.amount END),0) as total
        FROM ledger_entries le JOIN ledger_accounts la ON le.ledger_id=la.id
        JOIN account_groups ag ON la.group_id=ag.id
        WHERE ag.nature='Income' AND le.date <= ?
    """, (as_of,)).fetchone()['total']
    expense = conn.execute("""
        SELECT COALESCE(SUM(CASE WHEN le.entry_type='Dr' THEN le.amount ELSE -le.amount END),0) as total
        FROM ledger_entries le JOIN ledger_accounts la ON le.ledger_id=la.id
        JOIN account_groups ag ON la.group_id=ag.id
        WHERE ag.nature='Expense' AND le.date <= ?
    """, (as_of,)).fetchone()['total']
    net_profit = income - expense

    return jsonify({
        "as_of": as_of,
        "assets": assets,
        "liabilities": liabilities,
        "total_assets": round(total_assets, 2),
        "total_liabilities": round(total_liabs, 2),
        "net_profit": round(net_profit, 2),
        "balanced": round(abs(total_assets - total_liabs - net_profit), 2) < 1
    })

# ══════════════════════════════════════════════════════════════════════════════
# MODULE 12: PROFIT & LOSS
# ══════════════════════════════════════════════════════════════════════════════
@app.route('/api/reports/profit-loss')
def profit_loss():
    conn = db()
    from_d = request.args.get('from_date', date.today().replace(month=4, day=1).isoformat())
    to_d   = request.args.get('to_date', date.today().isoformat())

    def nature_breakdown(nature):
        rows = conn.execute("""
            SELECT ag.name as group_name,
                   la.name as account_name,
                   COALESCE(SUM(CASE
                       WHEN ? = 'Income' AND le.entry_type='Cr' THEN le.amount
                       WHEN ? = 'Income' AND le.entry_type='Dr' THEN -le.amount
                       WHEN ? = 'Expense' AND le.entry_type='Dr' THEN le.amount
                       WHEN ? = 'Expense' AND le.entry_type='Cr' THEN -le.amount
                       ELSE 0 END),0) as amount
            FROM account_groups ag
            JOIN ledger_accounts la ON la.group_id=ag.id
            LEFT JOIN ledger_entries le ON le.ledger_id=la.id AND le.date BETWEEN ? AND ?
            WHERE ag.nature=?
            GROUP BY ag.id, la.id
            HAVING amount != 0
            ORDER BY ag.sequence, la.name
        """, (nature, nature, nature, nature, from_d, to_d, nature)).fetchall()
        return rows_to_list(rows)

    income  = nature_breakdown('Income')
    expense = nature_breakdown('Expense')
    total_income  = sum(r['amount'] for r in income)
    total_expense = sum(r['amount'] for r in expense)

    # Cost of goods
    purchase_amt = conn.execute("""
        SELECT COALESCE(SUM(grand_total),0) as t FROM vouchers
        WHERE voucher_type='Purchase' AND date BETWEEN ? AND ? AND status='Posted'
    """, (from_d, to_d)).fetchone()['t']
    sales_amt = conn.execute("""
        SELECT COALESCE(SUM(grand_total),0) as t FROM vouchers
        WHERE voucher_type='Sales' AND date BETWEEN ? AND ? AND status='Posted'
    """, (from_d, to_d)).fetchone()['t']

    return jsonify({
        "from_date": from_d, "to_date": to_d,
        "income": income,
        "expense": expense,
        "total_income": round(total_income, 2),
        "total_expense": round(total_expense, 2),
        "net_profit": round(total_income - total_expense, 2),
        "sales_amount": round(sales_amt, 2),
        "purchase_amount": round(purchase_amt, 2),
        "gross_profit": round(sales_amt - purchase_amt, 2),
    })

# ══════════════════════════════════════════════════════════════════════════════
# MODULE 13: GST REPORTS
# ══════════════════════════════════════════════════════════════════════════════
@app.route('/api/reports/gst/gstr1')
def gstr1():
    conn = db()
    from_d = request.args.get('from_date', date.today().replace(day=1).isoformat())
    to_d   = request.args.get('to_date', date.today().isoformat())

    rows = conn.execute("""
        SELECT v.voucher_no, v.date, p.name as party_name, p.gstin,
               v.total_amount as taxable_value,
               COALESCE(SUM(vi.cgst_amt),0) as cgst,
               COALESCE(SUM(vi.sgst_amt),0) as sgst,
               COALESCE(SUM(vi.igst_amt),0) as igst,
               COALESCE(SUM(vi.cgst_amt+vi.sgst_amt+vi.igst_amt),0) as total_tax,
               v.grand_total
        FROM vouchers v
        JOIN voucher_items vi ON vi.voucher_id=v.id
        LEFT JOIN parties p ON v.party_id=p.id
        WHERE v.voucher_type='Sales' AND v.date BETWEEN ? AND ? AND v.status='Posted'
        GROUP BY v.id
        ORDER BY v.date DESC
    """, (from_d, to_d)).fetchall()

    # HSN summary
    hsn = conn.execute("""
        SELECT vi.hsn_code,
               SUM(vi.qty) as total_qty, vi.unit,
               SUM(vi.amount) as taxable_value,
               SUM(vi.cgst_amt) as cgst, SUM(vi.sgst_amt) as sgst,
               SUM(vi.igst_amt) as igst
        FROM voucher_items vi
        JOIN vouchers v ON vi.voucher_id=v.id
        WHERE v.voucher_type='Sales' AND v.date BETWEEN ? AND ? AND v.status='Posted'
              AND vi.hsn_code IS NOT NULL AND vi.hsn_code != ''
        GROUP BY vi.hsn_code
    """, (from_d, to_d)).fetchall()

    summary = {
        "total_taxable": round(sum(r['taxable_value'] for r in rows), 2),
        "total_cgst": round(sum(r['cgst'] for r in rows), 2),
        "total_sgst": round(sum(r['sgst'] for r in rows), 2),
        "total_igst": round(sum(r['igst'] for r in rows), 2),
        "total_tax": round(sum(r['total_tax'] for r in rows), 2),
        "grand_total": round(sum(r['grand_total'] for r in rows), 2),
        "invoice_count": len(rows),
    }
    return jsonify({
        "from_date": from_d, "to_date": to_d,
        "invoices": rows_to_list(rows),
        "hsn_summary": rows_to_list(hsn),
        "summary": summary
    })

@app.route('/api/reports/gst/gstr3b')
def gstr3b():
    conn = db()
    from_d = request.args.get('from_date', date.today().replace(day=1).isoformat())
    to_d   = request.args.get('to_date', date.today().isoformat())

    output = conn.execute("""
        SELECT COALESCE(SUM(vi.cgst_amt),0) as cgst, COALESCE(SUM(vi.sgst_amt),0) as sgst,
               COALESCE(SUM(vi.igst_amt),0) as igst, COALESCE(SUM(v.total_amount),0) as taxable
        FROM vouchers v JOIN voucher_items vi ON vi.voucher_id=v.id
        WHERE v.voucher_type='Sales' AND v.date BETWEEN ? AND ? AND v.status='Posted'
    """, (from_d, to_d)).fetchone()
    input_credit = conn.execute("""
        SELECT COALESCE(SUM(vi.cgst_amt),0) as cgst, COALESCE(SUM(vi.sgst_amt),0) as sgst,
               COALESCE(SUM(vi.igst_amt),0) as igst, COALESCE(SUM(v.total_amount),0) as taxable
        FROM vouchers v JOIN voucher_items vi ON vi.voucher_id=v.id
        WHERE v.voucher_type='Purchase' AND v.date BETWEEN ? AND ? AND v.status='Posted'
    """, (from_d, to_d)).fetchone()
    return jsonify({
        "from_date": from_d, "to_date": to_d,
        "output_tax": dict(output),
        "input_credit": dict(input_credit),
        "net_payable": {
            "cgst": round(output['cgst'] - input_credit['cgst'], 2),
            "sgst": round(output['sgst'] - input_credit['sgst'], 2),
            "igst": round(output['igst'] - input_credit['igst'], 2),
            "total": round((output['cgst']+output['sgst']+output['igst'])
                          -(input_credit['cgst']+input_credit['sgst']+input_credit['igst']), 2),
        }
    })

# ══════════════════════════════════════════════════════════════════════════════
# MODULE 14: COMPANY SETUP
# ══════════════════════════════════════════════════════════════════════════════
@app.route('/api/company', methods=['GET'])
def get_company():
    conn = db()
    row = conn.execute("SELECT * FROM company WHERE id=1").fetchone()
    return jsonify({"company": dict(row) if row else {}})

@app.route('/api/company', methods=['PUT'])
def update_company():
    data = request.json
    conn = db()
    fields = ['name','gstin','pan','drug_license_no','address','city','state','pincode',
              'phone','email','fy_start','currency','maintain_inventory','enable_gst',
              'enable_tds','multi_currency','bill_wise']
    sets = ', '.join(f"{f}=?" for f in fields if f in data)
    vals = [data[f] for f in fields if f in data]
    if sets:
        conn.execute(f"UPDATE company SET {sets}, updated_at=datetime('now') WHERE id=1", vals)
        conn.commit()
    return jsonify({"success": True})

# ══════════════════════════════════════════════════════════════════════════════
# EXTRA: BATCH MANAGEMENT
# ══════════════════════════════════════════════════════════════════════════════
@app.route('/api/batches', methods=['GET'])
def list_batches():
    conn = db()
    item_id = request.args.get('item_id', '')
    expiring = request.args.get('expiring_days', '')
    where, params = [], []
    if item_id:
        where.append("sb.item_id=?"); params.append(item_id)
    if expiring:
        where.append(f"sb.exp_date <= date('now', '+{int(expiring)} days')")
    where.append("sb.qty > 0")
    w = "WHERE " + " AND ".join(where)
    rows = conn.execute(f"""
        SELECT sb.*, si.name as item_name
        FROM stock_batches sb
        JOIN stock_items si ON sb.item_id=si.id
        {w}
        ORDER BY sb.exp_date
    """, params).fetchall()
    return jsonify({"batches": rows_to_list(rows)})

@app.route('/api/batches', methods=['POST'])
def create_batch():
    data = request.json
    conn = db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO stock_batches (item_id, batch_no, mfg_date, exp_date, qty, purchase_rate, mrp)
        VALUES (?,?,?,?,?,?,?)
    """, (data['item_id'], data['batch_no'], data.get('mfg_date'), data['exp_date'],
          data.get('qty', 0), data.get('purchase_rate', 0), data.get('mrp', 0)))
    conn.commit()
    return jsonify({"success": True, "id": cur.lastrowid}), 201

# ══════════════════════════════════════════════════════════════════════════════
# EXTRA: SEARCH (global)
# ══════════════════════════════════════════════════════════════════════════════
@app.route('/api/search')
def global_search():
    conn = db()
    q = request.args.get('q', '')
    if not q or len(q) < 2:
        return jsonify({"results": []})
    like = f'%{q}%'
    results = []
    # Vouchers
    for r in conn.execute("SELECT voucher_no as title,'voucher' as type, id FROM vouchers WHERE voucher_no LIKE ? LIMIT 5", (like,)):
        results.append(dict(r))
    # Parties
    for r in conn.execute("SELECT name as title,'party' as type, id FROM parties WHERE name LIKE ? OR gstin LIKE ? OR phone LIKE ? LIMIT 5", (like, like, like)):
        results.append(dict(r))
    # Stock
    for r in conn.execute("SELECT name as title,'stock' as type, id FROM stock_items WHERE name LIKE ? OR salt_composition LIKE ? OR hsn_code LIKE ? LIMIT 5", (like, like, like)):
        results.append(dict(r))
    # Ledgers
    for r in conn.execute("SELECT name as title,'ledger' as type, id FROM ledger_accounts WHERE name LIKE ? LIMIT 5", (like,)):
        results.append(dict(r))
    # Groups
    for r in conn.execute("SELECT name as title,'group' as type, id FROM account_groups WHERE name LIKE ? LIMIT 5", (like,)):
        results.append(dict(r))
    return jsonify({"results": results})

# ══════════════════════════════════════════════════════════════════════════════
# ERROR HANDLERS
# ══════════════════════════════════════════════════════════════════════════════
@app.errorhandler(404)
def not_found(e):
    return jsonify({"error": "Not found"}), 404

@app.errorhandler(500)
def server_error(e):
    return jsonify({"error": str(e)}), 500

# ──────────────────────────────────────────────
if __name__ == '__main__':
    init_db()
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('DEBUG', 'true').lower() == 'true'
    print(f"""
╔══════════════════════════════════════════╗
║   🦅 Eagle Pharmacy ERP — Backend        ║
║   Running on http://localhost:{port}        ║
║   Database: {DB_PATH:28s} ║
╚══════════════════════════════════════════╝
    """)
    app.run(host='0.0.0.0', port=port, debug=debug)
