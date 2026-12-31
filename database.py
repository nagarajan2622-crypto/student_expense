import os
import sqlite3
from datetime import date, timedelta
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "expense_tracker.db")

EXPENSE_CATEGORIES = [
    "Food",
    "Transportation",
    "Education",
    "Shopping",
    "Entertainment",
    "Accommodation",
    "Healthcare",
    "Other",
]


def get_db_connection(db_path=None):
    """Create and return a SQLite database connection with foreign keys enabled."""
    target_path = db_path or DB_PATH
    conn = sqlite3.connect(target_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path=None, seed=True):
    """Initialize database tables, constraints, indexes, and optional sample data."""
    conn = get_db_connection(db_path)
    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                amount REAL NOT NULL CHECK (amount > 0),
                category TEXT NOT NULL,
                expense_date TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS budgets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                month TEXT NOT NULL,
                amount REAL NOT NULL CHECK (amount >= 0),
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
                UNIQUE (user_id, month)
            )
            """
        )

        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_expenses_user_date
            ON expenses (user_id, expense_date)
            """
        )

        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_budgets_user_month
            ON budgets (user_id, month)
            """
        )

        conn.commit()

        if seed:
            user_count = cursor.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            if user_count == 0:
                seed_sample_data(conn)
    finally:
        conn.close()


def _shift_month(year, month, offset):
    """Return (year, month) shifted by offset months."""
    total_months = year * 12 + (month - 1) + offset
    new_year = total_months // 12
    new_month = (total_months % 12) + 1
    return new_year, new_month


def seed_sample_data(conn=None, db_path=None):
    """Populate realistic sample student data for demonstration."""
    owns_conn = conn is None
    if owns_conn:
        conn = get_db_connection(db_path)

    try:
        cursor = conn.cursor()
        existing = cursor.execute(
            "SELECT id FROM users WHERE email = ?", ("alex@college.edu",)
        ).fetchone()
        if existing:
            return existing["id"]

        hashed_pw = generate_password_hash("Student@123")
        cursor.execute(
            "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
            ("Alex Johnson", "alex@college.edu", hashed_pw),
        )
        user_id = cursor.lastrowid

        today = date.today()
        cur_y, cur_m = today.year, today.month

        # Budgets for the last 6 months including current month
        budget_amounts = [950.0, 1000.0, 1050.0, 950.0, 1100.0, 1200.0]
        for idx, offset in enumerate(range(-5, 1)):
            y, m = _shift_month(cur_y, cur_m, offset)
            month_str = f"{y:04d}-{m:02d}"
            cursor.execute(
                "INSERT OR IGNORE INTO budgets (user_id, month, amount) VALUES (?, ?, ?)",
                (user_id, month_str, budget_amounts[idx]),
            )

        # Current month expenses (total ₹1,015 out of ₹1,200 => 84.6%, triggers 80% warning alert)
        current_month_items = [
            ("Hostel Rent", 450.00, "Accommodation", 1),
            ("Campus Meal Plan", 185.00, "Food", 2),
            ("Data Structures Textbook", 68.00, "Education", 4),
            ("Metro & Bus Pass", 45.00, "Transportation", 5),
            ("Coffee & Study Snacks", 24.50, "Food", 7),
            ("Lab Manual & Printing", 32.00, "Education", 9),
            ("Movie & Bowling Night", 38.50, "Entertainment", 11),
            ("Winter Jacket", 98.00, "Shopping", 14),
            ("Pharmacy & Vitamins", 29.00, "Healthcare", 16),
            ("Laundry & Stationery", 45.00, "Other", min(today.day, 18)),
        ]

        sample_expenses = []
        for title, amount, category, day_num in current_month_items:
            safe_day = min(day_num, today.day)
            exp_date = date(cur_y, cur_m, safe_day).isoformat()
            sample_expenses.append((user_id, title, amount, category, exp_date))

        # Previous 5 months expenses for rich charts and reports
        prev_month_templates = [
            (-5, [
                ("Hostel Rent", 430.00, "Accommodation", 2),
                ("Canteen Meals", 170.00, "Food", 6),
                ("Semester Exam Fee", 120.00, "Education", 10),
                ("Bus Commute", 42.00, "Transportation", 15),
                ("Music Streaming", 12.00, "Entertainment", 20),
            ]),
            (-4, [
                ("Hostel Rent", 430.00, "Accommodation", 2),
                ("Groceries & Dinner", 190.00, "Food", 8),
                ("Online Python Course", 59.00, "Education", 12),
                ("College Backpack", 75.00, "Shopping", 18),
                ("Clinic Checkup", 35.00, "Healthcare", 22),
            ]),
            (-3, [
                ("Hostel Rent", 450.00, "Accommodation", 1),
                ("Cafeteria & Coffee", 205.00, "Food", 7),
                ("Lab Equipment", 85.00, "Education", 14),
                ("Train Ticket Home", 64.00, "Transportation", 19),
                ("Campus Fest Tickets", 48.00, "Entertainment", 24),
            ]),
            (-2, [
                ("Hostel Rent", 450.00, "Accommodation", 1),
                ("Mess & Snacks", 195.00, "Food", 5),
                ("Reference Books", 78.00, "Education", 11),
                ("Wireless Headphones", 89.00, "Shopping", 17),
                ("Metro Card Recharge", 45.00, "Transportation", 21),
            ]),
            (-1, [
                ("Hostel Rent", 450.00, "Accommodation", 1),
                ("Monthly Food & Tea", 215.00, "Food", 6),
                ("Workshop Registration", 95.00, "Education", 10),
                ("Running Shoes", 110.00, "Shopping", 15),
                ("Dental Checkup", 55.00, "Healthcare", 20),
                ("Weekend Cinema", 34.00, "Entertainment", 25),
            ]),
        ]

        for offset, items in prev_month_templates:
            y, m = _shift_month(cur_y, cur_m, offset)
            for title, amount, category, day_num in items:
                exp_date = date(y, m, day_num).isoformat()
                sample_expenses.append((user_id, title, amount, category, exp_date))

        cursor.executemany(
            """
            INSERT INTO expenses (user_id, title, amount, category, expense_date)
            VALUES (?, ?, ?, ?, ?)
            """,
            sample_expenses,
        )

        conn.commit()
        return user_id
    finally:
        if owns_conn:
            conn.close()


if __name__ == "__main__":
    init_db(seed=True)
    print(f"Database initialized at: {DB_PATH}")
