"""
Society Ledger Management System
For a Society with 8 Daughter Institutions:
DIET, DP, EC, MPTTI, MS(HS), MS(EM), MNP, CSM

Features:
- Separate login for each institute + Society Super Admin
- Custom Income / Expenditure Heads
- Income & Expenditure entry
- Requisition with Bill Upload
- Society: View all, Approve / Reject requisitions, View all attachments
- Reports (Summary, Ledger, by Institute)
"""

import os
import sqlite3
from datetime import datetime, date
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask import (
    Flask, render_template, request, redirect, url_for, flash,
    session, send_from_directory, jsonify, abort
)
from flask_login import (
    LoginManager, UserMixin, login_user, logout_user,
    login_required, current_user
)
import pandas as pd
from io import BytesIO
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
from reportlab.lib.units import inch

# ============================================================
# App Configuration
# ============================================================
app = Flask(__name__)
app.config['SECRET_KEY'] = 'basantapur-society-ledger-secret-key-2026-change-in-production'
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16 MB max upload
app.config['DATABASE'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'instance', 'ledger.db')

ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg', 'gif', 'webp'}

# Ensure folders exist
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(os.path.dirname(app.config['DATABASE']), exist_ok=True)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'warning'

# ============================================================
# Institutes Definition
# ============================================================
INSTITUTES = {
    'DIET': 'District Institute of Education & Training (DIET)',
    'DP': 'Degree Programme (DP)',
    'EC': 'Education College (EC)',
    'MPTTI': 'Model Primary Teacher Training Institute (MPTTI)',
    'MS(HS)': 'Model School (Higher Secondary)',
    'MS(EM)': 'Model School (English Medium)',
    'MNP': 'Model Nursery Primary (MNP)',
    'CSM': 'College of Science & Management (CSM)',
}

# ============================================================
# Database Helpers
# ============================================================
def get_db():
    conn = sqlite3.connect(app.config['DATABASE'])
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initialize database with tables and seed data."""
    conn = get_db()
    cur = conn.cursor()

    # Users
    cur.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('society', 'institute')),
            institute_code TEXT,
            full_name TEXT NOT NULL,
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Heads (custom categories)
    cur.execute('''
        CREATE TABLE IF NOT EXISTS heads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            type TEXT NOT NULL CHECK(type IN ('income', 'expenditure')),
            institute_code TEXT,
            is_global INTEGER DEFAULT 0,
            created_by INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (created_by) REFERENCES users(id)
        )
    ''')

    # Transactions (Income / Expenditure)
    cur.execute('''
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            institute_code TEXT NOT NULL,
            head_id INTEGER NOT NULL,
            type TEXT NOT NULL CHECK(type IN ('income', 'expenditure')),
            amount REAL NOT NULL CHECK(amount > 0),
            transaction_date DATE NOT NULL,
            description TEXT,
            reference_no TEXT,
            requisition_id INTEGER,
            created_by INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (head_id) REFERENCES heads(id),
            FOREIGN KEY (created_by) REFERENCES users(id),
            FOREIGN KEY (requisition_id) REFERENCES requisitions(id)
        )
    ''')

    # Requisitions
    cur.execute('''
        CREATE TABLE IF NOT EXISTS requisitions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            institute_code TEXT NOT NULL,
            amount REAL NOT NULL CHECK(amount > 0),
            description TEXT NOT NULL,
            head_id INTEGER,
            status TEXT DEFAULT 'pending' CHECK(status IN ('pending', 'approved', 'rejected')),
            bill_filename TEXT,
            bill_original_name TEXT,
            society_notes TEXT,
            requested_by INTEGER NOT NULL,
            requested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            reviewed_by INTEGER,
            reviewed_at TIMESTAMP,
            FOREIGN KEY (head_id) REFERENCES heads(id),
            FOREIGN KEY (requested_by) REFERENCES users(id),
            FOREIGN KEY (reviewed_by) REFERENCES users(id)
        )
    ''')

    conn.commit()

    # Seed Institutes as global heads? No, seed users and default heads
    # Check if users exist
    cur.execute('SELECT COUNT(*) FROM users')
    if cur.fetchone()[0] == 0:
        # Society Super Admin
        cur.execute('''
            INSERT INTO users (username, password_hash, role, institute_code, full_name)
            VALUES (?, ?, 'society', NULL, ?)
        ''', ('society', generate_password_hash('society@2026'), 'Society Super Admin'))

        # Institute users
        default_pass = generate_password_hash('institute@2026')
        for code, name in INSTITUTES.items():
            username = code.lower().replace('(', '').replace(')', '')
            cur.execute('''
                INSERT INTO users (username, password_hash, role, institute_code, full_name)
                VALUES (?, ?, 'institute', ?, ?)
            ''', (username, default_pass, code, name + ' Admin'))

        # Default Global Heads
        default_income_heads = [
            'Tuition Fees', 'Admission Fees', 'Government Grant', 'Donation',
            'Interest Income', 'Other Income', 'Hostel Fees', 'Exam Fees'
        ]
        default_exp_heads = [
            'Salary & Wages', 'Electricity Bill', 'Stationery & Printing',
            'Maintenance & Repair', 'Travel & Conveyance', 'Library Books',
            'Laboratory Expenses', 'Sports & Activities', 'Miscellaneous',
            'Building Rent', 'Internet & Communication', 'Staff Welfare'
        ]

        for h in default_income_heads:
            cur.execute('''
                INSERT INTO heads (name, type, is_global, created_by)
                VALUES (?, 'income', 1, 1)
            ''', (h,))
        for h in default_exp_heads:
            cur.execute('''
                INSERT INTO heads (name, type, is_global, created_by)
                VALUES (?, 'expenditure', 1, 1)
            ''', (h,))

        conn.commit()
        print("Database initialized with default users and heads.")

    conn.close()


# ============================================================
# User Model for Flask-Login
# ============================================================
class User(UserMixin):
    def __init__(self, id, username, role, institute_code, full_name):
        self.id = id
        self.username = username
        self.role = role
        self.institute_code = institute_code
        self.full_name = full_name

    @property
    def is_society(self):
        return self.role == 'society'

    @property
    def institute_name(self):
        if self.institute_code:
            return INSTITUTES.get(self.institute_code, self.institute_code)
        return 'Society (All Institutes)'


@login_manager.user_loader
def load_user(user_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT * FROM users WHERE id = ? AND is_active = 1', (user_id,))
    row = cur.fetchone()
    conn.close()
    if row:
        return User(row['id'], row['username'], row['role'], row['institute_code'], row['full_name'])
    return None


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def society_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_society:
            flash('Access denied. Society Super Admin only.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated


# ============================================================
# Routes: Auth
# ============================================================
@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip().lower()
        password = request.form.get('password', '')

        conn = get_db()
        cur = conn.cursor()
        cur.execute('SELECT * FROM users WHERE username = ? AND is_active = 1', (username,))
        row = cur.fetchone()
        conn.close()

        if row and check_password_hash(row['password_hash'], password):
            user = User(row['id'], row['username'], row['role'], row['institute_code'], row['full_name'])
            login_user(user, remember=True)
            flash(f'Welcome, {user.full_name}!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password.', 'danger')

    return render_template('login.html', institutes=INSTITUTES)


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))


# ============================================================
# Routes: Dashboard
# ============================================================
@app.route('/dashboard')
@login_required
def dashboard():
    conn = get_db()
    cur = conn.cursor()

    if current_user.is_society:
        # Society sees everything
        cur.execute('''
            SELECT institute_code,
                   SUM(CASE WHEN type='income' THEN amount ELSE 0 END) as total_income,
                   SUM(CASE WHEN type='expenditure' THEN amount ELSE 0 END) as total_exp
            FROM transactions
            GROUP BY institute_code
        ''')
        institute_summary = cur.fetchall()

        cur.execute("SELECT COUNT(*) FROM requisitions WHERE status='pending'")
        pending_count = cur.fetchone()[0]

        cur.execute('SELECT COUNT(*) FROM transactions')
        total_tx = cur.fetchone()[0]

        # Recent requisitions
        cur.execute('''
            SELECT r.*, u.full_name as requester
            FROM requisitions r
            JOIN users u ON r.requested_by = u.id
            ORDER BY r.requested_at DESC LIMIT 8
        ''')
        recent_reqs = cur.fetchall()

        # Overall totals
        cur.execute('''
            SELECT 
                SUM(CASE WHEN type='income' THEN amount ELSE 0 END) as income,
                SUM(CASE WHEN type='expenditure' THEN amount ELSE 0 END) as expenditure
            FROM transactions
        ''')
        totals = cur.fetchone()

    else:
        # Institute view
        code = current_user.institute_code
        cur.execute('''
            SELECT 
                SUM(CASE WHEN type='income' THEN amount ELSE 0 END) as income,
                SUM(CASE WHEN type='expenditure' THEN amount ELSE 0 END) as expenditure
            FROM transactions WHERE institute_code = ?
        ''', (code,))
        totals = cur.fetchone()

        cur.execute("SELECT COUNT(*) FROM requisitions WHERE institute_code=? AND status='pending'", (code,))
        pending_count = cur.fetchone()[0]

        cur.execute('SELECT COUNT(*) FROM transactions WHERE institute_code=?', (code,))
        total_tx = cur.fetchone()[0]

        cur.execute('''
            SELECT r.*, u.full_name as requester
            FROM requisitions r
            JOIN users u ON r.requested_by = u.id
            WHERE r.institute_code = ?
            ORDER BY r.requested_at DESC LIMIT 8
        ''', (code,))
        recent_reqs = cur.fetchall()

        institute_summary = None

    conn.close()

    income = totals['income'] or 0
    exp = totals['expenditure'] or 0
    balance = income - exp

    return render_template(
        'dashboard.html',
        institute_summary=institute_summary,
        pending_count=pending_count,
        total_tx=total_tx,
        recent_reqs=recent_reqs,
        income=income,
        expenditure=exp,
        balance=balance,
        institutes=INSTITUTES
    )


# ============================================================
# Routes: Heads (Custom Categories)
# ============================================================
@app.route('/heads')
@login_required
def heads():
    conn = get_db()
    cur = conn.cursor()

    if current_user.is_society:
        cur.execute('''
            SELECT h.*, u.full_name as creator
            FROM heads h
            LEFT JOIN users u ON h.created_by = u.id
            ORDER BY h.type, h.name
        ''')
    else:
        cur.execute('''
            SELECT h.*, u.full_name as creator
            FROM heads h
            LEFT JOIN users u ON h.created_by = u.id
            WHERE h.is_global = 1 OR h.institute_code = ?
            ORDER BY h.type, h.name
        ''', (current_user.institute_code,))

    all_heads = cur.fetchall()
    conn.close()
    return render_template('heads.html', heads=all_heads)


@app.route('/heads/add', methods=['POST'])
@login_required
def add_head():
    name = request.form.get('name', '').strip()
    htype = request.form.get('type', '')
    is_global = 1 if current_user.is_society and request.form.get('is_global') == '1' else 0
    institute_code = None if is_global else current_user.institute_code

    if not name or htype not in ('income', 'expenditure'):
        flash('Invalid head name or type.', 'danger')
        return redirect(url_for('heads'))

    conn = get_db()
    cur = conn.cursor()
    cur.execute('''
        INSERT INTO heads (name, type, institute_code, is_global, created_by)
        VALUES (?, ?, ?, ?, ?)
    ''', (name, htype, institute_code, is_global, current_user.id))
    conn.commit()
    conn.close()
    flash(f'Head "{name}" added successfully.', 'success')
    return redirect(url_for('heads'))


# ============================================================
# Routes: Income / Expenditure
# ============================================================
@app.route('/transactions')
@login_required
def transactions():
    conn = get_db()
    cur = conn.cursor()

    filter_type = request.args.get('type', '')
    filter_institute = request.args.get('institute', '')

    query = '''
        SELECT t.*, h.name as head_name, u.full_name as creator
        FROM transactions t
        JOIN heads h ON t.head_id = h.id
        LEFT JOIN users u ON t.created_by = u.id
        WHERE 1=1
    '''
    params = []

    if not current_user.is_society:
        query += ' AND t.institute_code = ?'
        params.append(current_user.institute_code)
    elif filter_institute:
        query += ' AND t.institute_code = ?'
        params.append(filter_institute)

    if filter_type in ('income', 'expenditure'):
        query += ' AND t.type = ?'
        params.append(filter_type)

    query += ' ORDER BY t.transaction_date DESC, t.id DESC LIMIT 200'

    cur.execute(query, params)
    rows = cur.fetchall()

    # Heads for form
    if current_user.is_society:
        cur.execute('SELECT * FROM heads ORDER BY type, name')
    else:
        cur.execute('''
            SELECT * FROM heads
            WHERE is_global=1 OR institute_code=?
            ORDER BY type, name
        ''', (current_user.institute_code,))
    heads_list = cur.fetchall()

    conn.close()
    return render_template(
        'transactions.html',
        transactions=rows,
        heads=heads_list,
        filter_type=filter_type,
        filter_institute=filter_institute,
        institutes=INSTITUTES
    )


@app.route('/transactions/add', methods=['POST'])
@login_required
def add_transaction():
    head_id = request.form.get('head_id')
    amount = request.form.get('amount')
    tdate = request.form.get('transaction_date')
    description = request.form.get('description', '').strip()
    reference_no = request.form.get('reference_no', '').strip()
    ttype = request.form.get('type')

    # Society can choose institute, institute user forced to own
    if current_user.is_society:
        institute_code = request.form.get('institute_code')
        if institute_code not in INSTITUTES:
            flash('Invalid institute selected.', 'danger')
            return redirect(url_for('transactions'))
    else:
        institute_code = current_user.institute_code

    try:
        amount = float(amount)
        if amount <= 0:
            raise ValueError
    except:
        flash('Invalid amount.', 'danger')
        return redirect(url_for('transactions'))

    if not head_id or not tdate or ttype not in ('income', 'expenditure'):
        flash('Please fill all required fields.', 'danger')
        return redirect(url_for('transactions'))

    conn = get_db()
    cur = conn.cursor()
    # Verify head type matches
    cur.execute('SELECT type FROM heads WHERE id=?', (head_id,))
    h = cur.fetchone()
    if not h or h['type'] != ttype:
        flash('Head type does not match transaction type.', 'danger')
        conn.close()
        return redirect(url_for('transactions'))

    cur.execute('''
        INSERT INTO transactions
        (institute_code, head_id, type, amount, transaction_date, description, reference_no, created_by)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (institute_code, head_id, ttype, amount, tdate, description, reference_no, current_user.id))
    conn.commit()
    conn.close()

    flash(f'{ttype.capitalize()} of ₹{amount:,.2f} recorded successfully.', 'success')
    return redirect(url_for('transactions'))


# ============================================================
# Routes: Requisitions
# ============================================================
@app.route('/requisitions')
@login_required
def requisitions():
    conn = get_db()
    cur = conn.cursor()

    status_filter = request.args.get('status', '')

    query = '''
        SELECT r.*, h.name as head_name, u.full_name as requester,
               u2.full_name as reviewer
        FROM requisitions r
        LEFT JOIN heads h ON r.head_id = h.id
        JOIN users u ON r.requested_by = u.id
        LEFT JOIN users u2 ON r.reviewed_by = u2.id
        WHERE 1=1
    '''
    params = []

    if not current_user.is_society:
        query += ' AND r.institute_code = ?'
        params.append(current_user.institute_code)

    if status_filter in ('pending', 'approved', 'rejected'):
        query += ' AND r.status = ?'
        params.append(status_filter)

    query += ' ORDER BY r.requested_at DESC'

    cur.execute(query, params)
    rows = cur.fetchall()

    # Heads for form (expenditure only)
    if current_user.is_society:
        cur.execute("SELECT * FROM heads WHERE type='expenditure' ORDER BY name")
    else:
        cur.execute('''
            SELECT * FROM heads
            WHERE type='expenditure' AND (is_global=1 OR institute_code=?)
            ORDER BY name
        ''', (current_user.institute_code,))
    heads_list = cur.fetchall()

    conn.close()
    return render_template(
        'requisitions.html',
        requisitions=rows,
        heads=heads_list,
        status_filter=status_filter,
        institutes=INSTITUTES
    )


@app.route('/requisitions/create', methods=['POST'])
@login_required
def create_requisition():
    if current_user.is_society:
        flash('Society Super Admin does not create requisitions. Institutes do.', 'warning')
        return redirect(url_for('requisitions'))

    amount = request.form.get('amount')
    description = request.form.get('description', '').strip()
    head_id = request.form.get('head_id') or None

    try:
        amount = float(amount)
        if amount <= 0:
            raise ValueError
    except:
        flash('Invalid amount.', 'danger')
        return redirect(url_for('requisitions'))

    if not description:
        flash('Description is required.', 'danger')
        return redirect(url_for('requisitions'))

    # Handle file upload
    bill_filename = None
    bill_original = None
    if 'bill' in request.files:
        file = request.files['bill']
        if file and file.filename and allowed_file(file.filename):
            original = secure_filename(file.filename)
            ext = original.rsplit('.', 1)[1].lower()
            bill_filename = f"req_{current_user.institute_code}_{datetime.now().strftime('%Y%m%d%H%M%S')}_{current_user.id}.{ext}"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], bill_filename))
            bill_original = original
        elif file and file.filename:
            flash('Invalid file type. Allowed: PDF, PNG, JPG, JPEG, GIF, WEBP', 'danger')
            return redirect(url_for('requisitions'))

    conn = get_db()
    cur = conn.cursor()
    cur.execute('''
        INSERT INTO requisitions
        (institute_code, amount, description, head_id, bill_filename, bill_original_name, requested_by)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (current_user.institute_code, amount, description, head_id, bill_filename, bill_original, current_user.id))
    conn.commit()
    conn.close()

    flash('Requisition submitted successfully. Waiting for Society approval.', 'success')
    return redirect(url_for('requisitions'))


@app.route('/requisitions/<int:req_id>/review', methods=['POST'])
@login_required
@society_required
def review_requisition(req_id):
    action = request.form.get('action')  # approve / reject
    notes = request.form.get('notes', '').strip()

    if action not in ('approve', 'reject'):
        flash('Invalid action.', 'danger')
        return redirect(url_for('requisitions'))

    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT * FROM requisitions WHERE id=?', (req_id,))
    req = cur.fetchone()

    if not req or req['status'] != 'pending':
        flash('Requisition not found or already reviewed.', 'warning')
        conn.close()
        return redirect(url_for('requisitions'))

    new_status = 'approved' if action == 'approve' else 'rejected'
    cur.execute('''
        UPDATE requisitions
        SET status=?, society_notes=?, reviewed_by=?, reviewed_at=CURRENT_TIMESTAMP
        WHERE id=?
    ''', (new_status, notes, current_user.id, req_id))

    # If approved, auto-create expenditure transaction
    if action == 'approve':
        head_id = req['head_id']
        if not head_id:
            # Find or create a default "Requisition Approved" head
            cur.execute("SELECT id FROM heads WHERE name='Approved Requisition' AND type='expenditure' AND is_global=1")
            h = cur.fetchone()
            if h:
                head_id = h['id']
            else:
                cur.execute('''
                    INSERT INTO heads (name, type, is_global, created_by)
                    VALUES ('Approved Requisition', 'expenditure', 1, ?)
                ''', (current_user.id,))
                head_id = cur.lastrowid

        cur.execute('''
            INSERT INTO transactions
            (institute_code, head_id, type, amount, transaction_date, description, reference_no, requisition_id, created_by)
            VALUES (?, ?, 'expenditure', ?, date('now'), ?, ?, ?, ?)
        ''', (
            req['institute_code'], head_id, req['amount'],
            f"Approved Requisition #{req_id}: {req['description']}",
            f"REQ-{req_id}", req_id, current_user.id
        ))

    conn.commit()
    conn.close()

    flash(f'Requisition #{req_id} has been {new_status}.', 'success')
    return redirect(url_for('requisitions'))


@app.route('/uploads/<filename>')
@login_required
def uploaded_file(filename):
    # Security: only society or the owning institute can view
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT institute_code FROM requisitions WHERE bill_filename=?', (filename,))
    row = cur.fetchone()
    conn.close()

    if not row:
        abort(404)

    if not current_user.is_society and current_user.institute_code != row['institute_code']:
        abort(403)

    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


# ============================================================
# Routes: Reports
# ============================================================
@app.route('/reports')
@login_required
def reports():
    return render_template('reports.html', institutes=INSTITUTES)


@app.route('/reports/summary')
@login_required
def report_summary():
    conn = get_db()
    cur = conn.cursor()

    from_date = request.args.get('from_date', '')
    to_date = request.args.get('to_date', '')
    institute = request.args.get('institute', '')

    query = '''
        SELECT t.institute_code, t.type, h.name as head_name,
               SUM(t.amount) as total, COUNT(*) as count
        FROM transactions t
        JOIN heads h ON t.head_id = h.id
        WHERE 1=1
    '''
    params = []

    if not current_user.is_society:
        query += ' AND t.institute_code = ?'
        params.append(current_user.institute_code)
    elif institute:
        query += ' AND t.institute_code = ?'
        params.append(institute)

    if from_date:
        query += ' AND t.transaction_date >= ?'
        params.append(from_date)
    if to_date:
        query += ' AND t.transaction_date <= ?'
        params.append(to_date)

    query += ' GROUP BY t.institute_code, t.type, h.name ORDER BY t.institute_code, t.type, h.name'

    cur.execute(query, params)
    rows = cur.fetchall()
    conn.close()

    return render_template(
        'report_summary.html',
        rows=rows,
        from_date=from_date,
        to_date=to_date,
        institute=institute,
        institutes=INSTITUTES
    )


@app.route('/reports/ledger')
@login_required
def report_ledger():
    conn = get_db()
    cur = conn.cursor()

    from_date = request.args.get('from_date', '')
    to_date = request.args.get('to_date', '')
    institute = request.args.get('institute', '')

    if not current_user.is_society and not institute:
        institute = current_user.institute_code

    query = '''
        SELECT t.*, h.name as head_name
        FROM transactions t
        JOIN heads h ON t.head_id = h.id
        WHERE 1=1
    '''
    params = []

    if not current_user.is_society:
        query += ' AND t.institute_code = ?'
        params.append(current_user.institute_code)
    elif institute:
        query += ' AND t.institute_code = ?'
        params.append(institute)

    if from_date:
        query += ' AND t.transaction_date >= ?'
        params.append(from_date)
    if to_date:
        query += ' AND t.transaction_date <= ?'
        params.append(to_date)

    query += ' ORDER BY t.transaction_date, t.id'

    cur.execute(query, params)
    rows = cur.fetchall()
    conn.close()

    # Calculate running balance
    balance = 0
    ledger = []
    for r in rows:
        if r['type'] == 'income':
            balance += r['amount']
        else:
            balance -= r['amount']
        ledger.append({**dict(r), 'balance': balance})

    return render_template(
        'report_ledger.html',
        ledger=ledger,
        from_date=from_date,
        to_date=to_date,
        institute=institute,
        institutes=INSTITUTES,
        final_balance=balance
    )


@app.route('/reports/export/excel')
@login_required
def export_excel():
    conn = get_db()
    query = '''
        SELECT t.transaction_date as Date, t.institute_code as Institute,
               t.type as Type, h.name as Head, t.amount as Amount,
               t.description as Description, t.reference_no as Reference
        FROM transactions t
        JOIN heads h ON t.head_id = h.id
    '''
    params = []
    if not current_user.is_society:
        query += ' WHERE t.institute_code = ?'
        params.append(current_user.institute_code)
    query += ' ORDER BY t.transaction_date DESC'

    df = pd.read_sql_query(query, conn, params=params)
    conn.close()

    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='Ledger')
    output.seek(0)

    from flask import send_file
    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=f'ledger_export_{datetime.now().strftime("%Y%m%d")}.xlsx'
    )


# ============================================================
# Routes: Users (Society only - view)
# ============================================================
@app.route('/users')
@login_required
@society_required
def users_list():
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT id, username, role, institute_code, full_name, is_active, created_at FROM users ORDER BY role, institute_code')
    users = cur.fetchall()
    conn.close()
    return render_template('users.html', users=users, institutes=INSTITUTES)


# ============================================================
# Main
# ============================================================
if __name__ == '__main__':
    init_db()
    print("=" * 60)
    print("Society Ledger Management System")
    print("=" * 60)
    print("Default Logins:")
    print("  Society Super Admin : username = society   | password = society@2026")
    print("  Institute users     : username = diet / dp / ec / mptti / mshs / msem / mnp / csm")
    print("                        password = institute@2026  (for all institutes)")
    print("=" * 60)
    print("Starting server at http://127.0.0.1:5000")
    app.run(debug=True, host='0.0.0.0', port=5000)
