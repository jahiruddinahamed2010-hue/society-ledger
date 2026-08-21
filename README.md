# Society Ledger Management System

A complete web-based **Ledger / Accounts Management System** for an Education Society that has **8 daughter institutions**.

## Institutions Supported

| Code     | Full Name                                      |
|----------|------------------------------------------------|
| DIET     | District Institute of Education & Training     |
| DP       | Degree Programme                               |
| EC       | Education College                              |
| MPTTI    | Model Primary Teacher Training Institute       |
| MS(HS)   | Model School (Higher Secondary)                |
| MS(EM)   | Model School (English Medium)                  |
| MNP      | Model Nursery Primary                          |
| CSM      | College of Science & Management                |

## Features

### 1. Separate Login Credentials
- **Society Super Admin** – full control over all institutes
- **8 Institute Admins** – each can only see and manage their own data

### 2. Income & Expenditure
- Record income and expenditure with custom heads
- Filter by type and institute (Society view)
- Automatic linking when requisitions are approved

### 3. Custom Heads
- Pre-loaded global heads (Tuition Fees, Salary, Electricity etc.)
- Institutes can create their own custom heads
- Society can create global heads available to everyone

### 4. Requisition Workflow
- Institute users create requisitions (payment/expense requests)
- Upload bill / invoice (PDF or image)
- Society Super Admin can **View**, **Approve** or **Reject**
- On **Approve** → automatically posted as Expenditure in the ledger

### 5. Attachments
- Society can view **all** uploaded bills from every institute
- Institute users can only view their own bills

### 6. Reports
- **Summary Report** – totals by Head & Institute (with date filters)
- **Detailed Ledger** – day-wise transactions + running balance
- **Excel Export** – download all transactions as `.xlsx`

---

## Default Login Credentials

| Role                  | Username   | Password          |
|-----------------------|------------|-------------------|
| Society Super Admin   | `society`  | `society@2026`    |
| DIET                  | `diet`     | `institute@2026`  |
| DP                    | `dp`       | `institute@2026`  |
| EC                    | `ec`       | `institute@2026`  |
| MPTTI                 | `mptti`    | `institute@2026`  |
| MS(HS)                | `mshs`     | `institute@2026`  |
| MS(EM)                | `msem`     | `institute@2026`  |
| MNP                   | `mnp`      | `institute@2026`  |
| CSM                   | `csm`      | `institute@2026`  |

> **Important:** Change these passwords before real use.

---

## How to Run

### Requirements
- Python 3.8+
- Packages: `flask`, `flask-login`, `werkzeug`, `pandas`, `openpyxl`

### Installation & Start

```bash
# 1. Go to the project folder
cd society_ledger

# 2. (Optional but recommended) Create virtual environment
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux / Mac:
source venv/bin/activate

# 3. Install dependencies
pip install flask flask-login werkzeug pandas openpyxl reportlab pillow

# 4. Run the application
python app.py
```

Open browser: **http://127.0.0.1:5000**

---

## Folder Structure

```
society_ledger/
├── app.py                 # Main application
├── instance/
│   └── ledger.db          # SQLite database (auto-created)
├── uploads/               # Uploaded bills (auto-created)
├── templates/             # HTML templates
│   ├── base.html
│   ├── login.html
│   ├── dashboard.html
│   ├── transactions.html
│   ├── requisitions.html
│   ├── heads.html
│   ├── reports.html
│   ├── report_summary.html
│   ├── report_ledger.html
│   └── users.html
├── static/
└── README.md
```

---

## Security Notes for Production

1. Change `SECRET_KEY` in `app.py`
2. Change all default passwords
3. Run behind a proper WSGI server (gunicorn / waitress) + Nginx
4. Use HTTPS
5. Restrict file upload types and scan for malware if needed
6. Take regular backups of `instance/ledger.db` and `uploads/` folder

---

## Developed for
Education Society with multiple daughter institutions (DIET, DP, EC, MPTTI, MS(HS), MS(EM), MNP, CSM)

---

**© 2026 Society Ledger Management System**
