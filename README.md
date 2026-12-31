# Student Expense Tracker

A complete, responsive full-stack web application built with **Python (Flask)**, **SQLite**, **Bootstrap 5**, and **Chart.js** to help college students record daily expenses, manage monthly budgets, receive automatic spending alerts, and export financial reports.

---

## Key Features

1. **Student Authentication (Session-Based)**
   - Secure registration and login using `Werkzeug` password hashing (`scrypt`/`pbkdf2`) and Flask HTTP-only sessions.
   - Strict data isolation: every student can view, edit, and delete only their own expenses and budgets.
   - CSRF protection on all state-changing forms.

2. **Interactive Financial Dashboard**
   - Month selector to inspect any month's financial summary.
   - KPI cards for **Total Monthly Expenses**, **Monthly Budget**, **Remaining Budget**, and **Number of Transactions**.
   - Recent transactions table and category-wise spending summary.

3. **Expense Management & Categories**
   - Add, edit, and delete expenses with validation for title, positive amount, category, and date.
   - Supports 8 standard student categories: `Food`, `Transportation`, `Education`, `Shopping`, `Entertainment`, `Accommodation`, `Healthcare`, and `Other`.

4. **Monthly Budget Management & Automatic Alert System**
   - Maintain separate spending budgets per month (`YYYY-MM`).
   - Automatic tiered budget notifications with visual progress bars:
     - **80% – 89.9%**: Warning Notification (Orange)
     - **90% – 99.9%**: High Spending Alert (Deep Orange)
     - **100%+**: Budget Exceeded Alert (Red)

5. **Visual Analytics (Chart.js)**
   - **Category-wise Doughnut/Pie Chart** for spending distribution.
   - **6-Month Bar Chart** comparing monthly expenses vs. monthly budgets.
   - **Spending Trend Line Chart** displaying daily and cumulative spending across the selected month.

6. **Monthly Reports & CSV Export**
   - Filter transaction history by month, category, and search keyword.
   - View category totals, averages, and monthly budget status.
   - One-click **CSV Export** for offline analysis in Excel or Google Sheets.

7. **Student Profile**
   - View account statistics (total transactions, all-time spending, budgeted months).
   - Update student name/email or change password securely.

---

## Project Structure

```text
Student_Expense_Tracker/
├── app.py                  # Flask application, routes, validation, analytics & CSV export
├── database.py             # SQLite connection, schema initialization, and sample data seeder
├── requirements.txt        # Python dependencies
├── README.md               # Documentation & setup guide
├── expense_tracker.db      # SQLite database (created automatically on startup)
├── templates/
│   ├── base.html           # Responsive sidebar + topbar layout & shared modals
│   ├── login.html          # Student login page
│   ├── register.html       # Student registration page
│   ├── dashboard.html      # Main dashboard, budget alerts, charts & recent expenses
│   ├── add_expense.html    # Create expense form
│   ├── edit_expense.html   # Edit expense form
│   ├── reports.html        # Filterable monthly reports & CSV export
│   └── profile.html        # Student profile & password management
└── static/
    ├── css/
    │   └── style.css       # Custom theme styling
    └── js/
        └── script.js       # Client validation, modal triggers & Chart.js rendering
```

---

## Database Schema

- **`users`**: `id` (PK), `name`, `email` (UNIQUE), `password` (hashed)
- **`expenses`**: `id` (PK), `user_id` (FK -> `users.id`), `title`, `amount` (`CHECK amount > 0`), `category`, `expense_date` (`YYYY-MM-DD`)
- **`budgets`**: `id` (PK), `user_id` (FK -> `users.id`), `month` (`YYYY-MM`), `amount` (`CHECK amount >= 0`), `UNIQUE (user_id, month)`

---

## Setup & Execution Instructions (VS Code on Windows 10 / 11)

1. **Open the Project in Visual Studio Code:**
   - Open VS Code -> **File** -> **Open Folder...** -> select the `Student_Expense_Tracker` folder.
   - Open the integrated terminal in VS Code using **`Ctrl + ~`** (or **Terminal** -> **New Terminal**).

2. **(Optional, Recommended) Create & Activate a Virtual Environment:**

   **In VS Code PowerShell Terminal:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
   *(If PowerShell blocks script execution, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first, or switch the terminal profile to Command Prompt `cmd` and run `.venv\Scripts\activate.bat`.)*

3. **Install Dependencies via `pip`:**
   ```powershell
   pip install -r requirements.txt
   ```

4. **Run the Application:**
   ```powershell
   python app.py
   ```
   *(The SQLite database `expense_tracker.db` is created and seeded automatically on startup. You can also initialize it manually anytime with `python database.py`.)*

5. **Open in Your Browser:**
   Ctrl+Click or visit **`http://127.0.0.1:5000`** in Chrome, Edge, or Firefox.

---

## Sample Test Account

On initial startup, `database.py` automatically seeds a demo student account with 6 months of sample budgets and expenses:

- **Email:** `alex@college.edu`
- **Password:** `Student@123`

You can also register a brand-new student account from `/register` to test an empty-state account from scratch.

---

## College Presentation Overview

### Problem Statement
College students often struggle to track small daily expenses (meals, transit, stationery, subscriptions), leading to mid-month cash shortages and lack of visibility into spending categories.

### Solution Architecture
- **Presentation Tier:** Bootstrap 5 responsive UI with sidebar navigation and interactive Chart.js visualizations.
- **Application Tier:** Flask MVC-style routing with session-based authentication, server-side input validation, parameterized SQL queries, and automatic budget threshold evaluation.
- **Data Tier:** Normalized SQLite relational database with foreign-key cascading and per-user, per-month unique budget constraints.
