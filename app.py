import calendar
import csv
import io
import math
import os
import re
import secrets
from datetime import date, datetime
from functools import wraps
from urllib.parse import urlparse

from flask import (
    Flask,
    Response,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from database import DB_PATH, EXPENSE_CATEGORIES, get_db_connection, init_db

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
MONTH_REGEX = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
MIN_EXPENSE_DATE = date(2000, 1, 1)
MAX_AMOUNT = 10_000_000.0

CATEGORY_COLORS = {
    "Food": "#2563eb",
    "Transportation": "#0ea5e9",
    "Education": "#16a34a",
    "Shopping": "#f59e0b",
    "Entertainment": "#8b5cf6",
    "Accommodation": "#ec4899",
    "Healthcare": "#ef4444",
    "Other": "#64748b",
}

CATEGORY_ICONS = {
    "Food": "bi-cup-hot",
    "Transportation": "bi-bus-front",
    "Education": "bi-book",
    "Shopping": "bi-bag",
    "Entertainment": "bi-controller",
    "Accommodation": "bi-house-door",
    "Healthcare": "bi-heart-pulse",
    "Other": "bi-three-dots",
}


def format_inr(value, include_symbol=True):
    """Format a numeric amount using Indian numbering (en-IN) and the ₹ symbol."""
    try:
        num = round(float(value), 2)
    except (TypeError, ValueError):
        num = 0.0
    negative = num < 0
    num = abs(num)
    whole = int(num)
    frac = round(num - whole, 2)
    if frac >= 1.0:
        whole += 1
        frac = 0.0

    s = str(whole)
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        formatted_whole = ",".join(reversed(groups)) + "," + last3
    else:
        formatted_whole = s

    paise = round(frac * 100)
    if paise > 0:
        formatted_num = f"{formatted_whole}.{paise:02d}"
    else:
        formatted_num = formatted_whole

    if not include_symbol:
        return f"-{formatted_num}" if negative else formatted_num
    return f"-₹{formatted_num}" if negative else f"₹{formatted_num}"


def create_app(db_path=None, seed_db=False):
    """Application factory for Student Expense Tracker."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get(
        "SECRET_KEY", "student-expense-tracker-secret-key-2026"
    )
    app.config["DATABASE_PATH"] = db_path or DB_PATH
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    init_db(app.config["DATABASE_PATH"], seed=seed_db)

    def get_db():
        if "db" not in g:
            g.db = get_db_connection(app.config["DATABASE_PATH"])
        return g.db

    @app.teardown_appcontext
    def close_db(exception=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def get_csrf_token():
        if "_csrf_token" not in session:
            session["_csrf_token"] = secrets.token_hex(16)
        return session["_csrf_token"]

    @app.before_request
    def protect_csrf():
        if request.method == "POST":
            token = session.get("_csrf_token")
            form_token = request.form.get("csrf_token") or request.headers.get(
                "X-CSRFToken"
            )
            if not token or not form_token or not secrets.compare_digest(token, form_token):
                abort(403, description="Invalid or missing CSRF token.")

    @app.context_processor
    def inject_globals():
        return {
            "csrf_token": get_csrf_token,
            "categories": EXPENSE_CATEGORIES,
            "category_colors": CATEGORY_COLORS,
            "category_icons": CATEGORY_ICONS,
            "current_year": date.today().year,
            "today_iso": date.today().isoformat(),
            "current_month_iso": date.today().strftime("%Y-%m"),
        }

    @app.template_filter("currency")
    def format_currency(value):
        return format_inr(value)

    @app.template_filter("month_label")
    def format_month_label(month_str):
        if not month_str or not MONTH_REGEX.match(month_str):
            return month_str or ""
        dt = datetime.strptime(month_str + "-01", "%Y-%m-%d")
        return dt.strftime("%B %Y")

    def login_required(view):
        @wraps(view)
        def wrapped_view(*args, **kwargs):
            if "user_id" not in session:
                flash("Please log in to access your expense dashboard.", "warning")
                return redirect(url_for("login", next=request.path))
            return view(*args, **kwargs)

        return wrapped_view

    def is_safe_redirect_url(target):
        if not target:
            return False
        parsed = urlparse(target)
        return parsed.scheme == "" and parsed.netloc == "" and target.startswith("/")

    def parse_month_param(raw_month):
        default_month = date.today().strftime("%Y-%m")
        if not raw_month:
            return default_month, True
        cleaned = raw_month.strip()
        if MONTH_REGEX.match(cleaned):
            return cleaned, True
        return default_month, False

    def validate_expense_form(form):
        title = (form.get("title") or "").strip()
        amount_raw = (form.get("amount") or "").strip()
        category = (form.get("category") or "").strip()
        expense_date_raw = (form.get("expense_date") or "").strip()

        errors = []
        if not title:
            errors.append("Expense title is required.")
        elif len(title) > 120:
            errors.append("Expense title must be 120 characters or fewer.")

        amount = None
        try:
            amount = float(amount_raw)
            if not math.isfinite(amount) or amount <= 0:
                errors.append("Amount must be greater than zero.")
            elif amount > MAX_AMOUNT:
                errors.append(f"Amount cannot exceed {format_inr(MAX_AMOUNT)}.")
            else:
                amount = round(amount, 2)
        except ValueError:
            errors.append("Please enter a valid numeric amount.")

        if category not in EXPENSE_CATEGORIES:
            errors.append("Please select a valid expense category.")

        parsed_date = None
        if not expense_date_raw:
            errors.append("Expense date is required.")
        else:
            try:
                parsed_date = datetime.strptime(expense_date_raw, "%Y-%m-%d").date()
                if parsed_date < MIN_EXPENSE_DATE:
                    errors.append("Expense date cannot be earlier than year 2000.")
                elif parsed_date > date.today():
                    errors.append("Expense date cannot be in the future.")
            except ValueError:
                errors.append("Please enter a valid date in YYYY-MM-DD format.")

        return errors, {
            "title": title,
            "amount": amount,
            "category": category,
            "expense_date": parsed_date.isoformat() if parsed_date else expense_date_raw,
        }

    def compute_budget_status(total_expenses, budget_amount):
        if budget_amount is None:
            return {
                "has_budget": False,
                "budget_amount": 0.0,
                "total_expenses": round(total_expenses, 2),
                "remaining_budget": None,
                "percentage": 0.0,
                "progress_width": 0.0,
                "level": "none",
                "title": "No Monthly Budget Set",
                "message": "Set a monthly spending budget to unlock automatic spending alerts and remaining balance tracking.",
            }

        remaining = round(budget_amount - total_expenses, 2)
        if budget_amount == 0:
            pct = 100.0 if total_expenses > 0 else 0.0
        else:
            pct = round((total_expenses / budget_amount) * 100, 1)

        if pct >= 100:
            level = "danger"
            title = "Budget Exceeded!"
            if remaining < 0:
                message = (
                    f"You have spent {pct:.1f}% of your budget and exceeded it by "
                    f"{format_inr(abs(remaining))}. Remaining budget: {format_inr(remaining)}."
                )
            else:
                message = (
                    f"You have reached {pct:.1f}% of your monthly budget. "
                    f"Remaining budget: ₹0."
                )
        elif pct >= 90:
            level = "high"
            title = "High Spending Alert!"
            message = (
                f"You have used {pct:.1f}% of your monthly budget. "
                f"Only {format_inr(remaining)} remaining!"
            )
        elif pct >= 80:
            level = "warning"
            title = "Budget Warning!"
            message = (
                f"You have reached {pct:.1f}% of your monthly budget. "
                f"Remaining budget: {format_inr(remaining)}."
            )
        else:
            level = "success"
            title = "On Track"
            message = (
                f"You have used {pct:.1f}% of your monthly budget. "
                f"Remaining budget: {format_inr(remaining)}."
            )

        return {
            "has_budget": True,
            "budget_amount": round(budget_amount, 2),
            "total_expenses": round(total_expenses, 2),
            "remaining_budget": remaining,
            "percentage": pct,
            "progress_width": min(pct, 100.0),
            "level": level,
            "title": title,
            "message": message,
        }

    def shift_month_str(month_str, offset):
        year, month = map(int, month_str.split("-"))
        total = year * 12 + (month - 1) + offset
        return f"{total // 12:04d}-{(total % 12) + 1:02d}"

    def build_analytics_payload(db, user_id, selected_month):
        # 1. Category-wise totals for selected month
        cat_rows = db.execute(
            """
            SELECT category, COALESCE(SUM(amount), 0) AS total, COUNT(*) AS cnt
            FROM expenses
            WHERE user_id = ? AND substr(expense_date, 1, 7) = ?
            GROUP BY category
            ORDER BY total DESC
            """,
            (user_id, selected_month),
        ).fetchall()

        cat_labels = [row["category"] for row in cat_rows]
        cat_values = [round(float(row["total"]), 2) for row in cat_rows]
        cat_counts = [int(row["cnt"]) for row in cat_rows]
        cat_colors = [CATEGORY_COLORS.get(c, "#64748b") for c in cat_labels]

        # 2. Monthly expense bar chart (6 months ending at selected_month)
        month_keys = [shift_month_str(selected_month, offset) for offset in range(-5, 1)]
        start_month = month_keys[0]
        end_month = month_keys[-1]

        monthly_exp_rows = db.execute(
            """
            SELECT substr(expense_date, 1, 7) AS m, COALESCE(SUM(amount), 0) AS total
            FROM expenses
            WHERE user_id = ? AND substr(expense_date, 1, 7) BETWEEN ? AND ?
            GROUP BY m
            """,
            (user_id, start_month, end_month),
        ).fetchall()
        exp_map = {row["m"]: round(float(row["total"]), 2) for row in monthly_exp_rows}

        monthly_budget_rows = db.execute(
            """
            SELECT month, amount
            FROM budgets
            WHERE user_id = ? AND month BETWEEN ? AND ?
            """,
            (user_id, start_month, end_month),
        ).fetchall()
        budget_map = {row["month"]: round(float(row["amount"]), 2) for row in monthly_budget_rows}

        monthly_labels = [
            datetime.strptime(mk + "-01", "%Y-%m-%d").strftime("%b %Y")
            for mk in month_keys
        ]
        monthly_expenses = [exp_map.get(mk, 0.0) for mk in month_keys]
        monthly_budgets = [budget_map.get(mk, 0.0) for mk in month_keys]

        # 3. Spending trend chart (daily & cumulative across selected month)
        year_num, month_num = map(int, selected_month.split("-"))
        days_in_month = calendar.monthrange(year_num, month_num)[1]
        daily_rows = db.execute(
            """
            SELECT CAST(substr(expense_date, 9, 2) AS INTEGER) AS day_num,
                   COALESCE(SUM(amount), 0) AS total
            FROM expenses
            WHERE user_id = ? AND substr(expense_date, 1, 7) = ?
            GROUP BY day_num
            ORDER BY day_num ASC
            """,
            (user_id, selected_month),
        ).fetchall()
        daily_map = {int(row["day_num"]): round(float(row["total"]), 2) for row in daily_rows}

        trend_labels = [str(d) for d in range(1, days_in_month + 1)]
        daily_values = []
        cumulative_values = []
        running = 0.0
        for d in range(1, days_in_month + 1):
            val = daily_map.get(d, 0.0)
            running = round(running + val, 2)
            daily_values.append(val)
            cumulative_values.append(running)

        return {
            "month": selected_month,
            "month_label": format_month_label(selected_month),
            "category_chart": {
                "labels": cat_labels,
                "values": cat_values,
                "counts": cat_counts,
                "colors": cat_colors,
            },
            "monthly_chart": {
                "labels": monthly_labels,
                "month_keys": month_keys,
                "expenses": monthly_expenses,
                "budgets": monthly_budgets,
            },
            "trend_chart": {
                "labels": trend_labels,
                "daily_values": daily_values,
                "cumulative_values": cumulative_values,
            },
        }

    # ------------------------ Authentication Routes ------------------------

    @app.route("/")
    def index():
        if "user_id" in session:
            return redirect(url_for("dashboard"))
        return redirect(url_for("login"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if "user_id" in session:
            return redirect(url_for("dashboard"))

        form_data = {"name": "", "email": ""}
        if request.method == "POST":
            name = (request.form.get("name") or "").strip()
            email = (request.form.get("email") or "").strip().lower()
            password = request.form.get("password") or ""
            confirm_password = request.form.get("confirm_password") or ""
            form_data = {"name": name, "email": email}

            errors = []
            if len(name) < 2 or len(name) > 80:
                errors.append("Full name must be between 2 and 80 characters.")
            if not email or not EMAIL_REGEX.match(email) or len(email) > 120:
                errors.append("Please enter a valid email address.")
            if len(password) < 6:
                errors.append("Password must be at least 6 characters long.")
            if password != confirm_password:
                errors.append("Passwords do not match.")

            db = get_db()
            if not errors:
                existing = db.execute(
                    "SELECT id FROM users WHERE email = ?", (email,)
                ).fetchone()
                if existing:
                    errors.append("An account with this email already exists.")

            if errors:
                for err in errors:
                    flash(err, "danger")
                return render_template("register.html", form_data=form_data), 400

            hashed_password = generate_password_hash(password)
            db.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                (name, email, hashed_password),
            )
            db.commit()
            flash("Registration successful! You can now log in.", "success")
            return redirect(url_for("login"))

        return render_template("register.html", form_data=form_data)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if "user_id" in session:
            return redirect(url_for("dashboard"))

        email_value = ""
        if request.method == "POST":
            email = (request.form.get("email") or "").strip().lower()
            password = request.form.get("password") or ""
            email_value = email

            if not email or not password:
                flash("Please enter both email and password.", "danger")
                return render_template("login.html", email=email_value), 400

            db = get_db()
            user = db.execute(
                "SELECT id, name, email, password_hash FROM users WHERE email = ?", (email,)
            ).fetchone()

            if user and check_password_hash(user["password_hash"], password):
                session.clear()
                session["user_id"] = user["id"]
                session["user_name"] = user["name"]
                session["user_email"] = user["email"]
                session["_csrf_token"] = secrets.token_hex(16)
                flash(f"Welcome back, {user['name']}!", "success")

                next_url = request.args.get("next") or request.form.get("next")
                if is_safe_redirect_url(next_url):
                    return redirect(next_url)
                return redirect(url_for("dashboard"))

            flash("Invalid email or password. Please try again.", "danger")
            return render_template("login.html", email=email_value), 401

        return render_template("login.html", email=email_value)

    @app.route("/logout", methods=["GET", "POST"])
    def logout():
        session.clear()
        flash("You have been logged out safely.", "info")
        return redirect(url_for("login"))

    # ------------------------ Dashboard & Budget Routes ------------------------

    @app.route("/dashboard")
    @login_required
    def dashboard():
        user_id = session["user_id"]
        selected_month, is_valid_month = parse_month_param(request.args.get("month"))
        if not is_valid_month and request.args.get("month"):
            flash("Invalid month filter provided. Showing current month.", "warning")

        db = get_db()

        summary_row = db.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS total_expenses, COUNT(*) AS tx_count
            FROM expenses
            WHERE user_id = ? AND substr(expense_date, 1, 7) = ?
            """,
            (user_id, selected_month),
        ).fetchone()
        total_expenses = round(float(summary_row["total_expenses"]), 2)
        tx_count = int(summary_row["tx_count"])

        budget_row = db.execute(
            "SELECT id, amount FROM budgets WHERE user_id = ? AND month = ?",
            (user_id, selected_month),
        ).fetchone()
        budget_amount = float(budget_row["amount"]) if budget_row else None
        budget_status = compute_budget_status(total_expenses, budget_amount)

        recent_transactions = db.execute(
            """
            SELECT id, title, amount, category, expense_date
            FROM expenses
            WHERE user_id = ? AND substr(expense_date, 1, 7) = ?
            ORDER BY expense_date DESC, id DESC
            LIMIT 8
            """,
            (user_id, selected_month),
        ).fetchall()

        cat_rows = db.execute(
            """
            SELECT category, COALESCE(SUM(amount), 0) AS total, COUNT(*) AS cnt
            FROM expenses
            WHERE user_id = ? AND substr(expense_date, 1, 7) = ?
            GROUP BY category
            ORDER BY total DESC
            """,
            (user_id, selected_month),
        ).fetchall()

        category_summary = []
        for row in cat_rows:
            cat_total = round(float(row["total"]), 2)
            share = round((cat_total / total_expenses) * 100, 1) if total_expenses > 0 else 0.0
            category_summary.append(
                {
                    "category": row["category"],
                    "total": cat_total,
                    "count": int(row["cnt"]),
                    "share": share,
                    "color": CATEGORY_COLORS.get(row["category"], "#64748b"),
                    "icon": CATEGORY_ICONS.get(row["category"], "bi-tag"),
                }
            )

        all_budgets_rows = db.execute(
            """
            SELECT b.id, b.month, b.amount AS budget_amount,
                   COALESCE(SUM(e.amount), 0) AS spent_amount
            FROM budgets b
            LEFT JOIN expenses e
                ON e.user_id = b.user_id AND substr(e.expense_date, 1, 7) = b.month
            WHERE b.user_id = ?
            GROUP BY b.id, b.month, b.amount
            ORDER BY b.month DESC
            """,
            (user_id,),
        ).fetchall()

        all_budgets = []
        for b in all_budgets_rows:
            b_amt = round(float(b["budget_amount"]), 2)
            s_amt = round(float(b["spent_amount"]), 2)
            rem = round(b_amt - s_amt, 2)
            pct = round((s_amt / b_amt) * 100, 1) if b_amt > 0 else (100.0 if s_amt > 0 else 0.0)
            all_budgets.append(
                {
                    "id": b["id"],
                    "month": b["month"],
                    "budget_amount": b_amt,
                    "spent_amount": s_amt,
                    "remaining_amount": rem,
                    "percentage": pct,
                }
            )

        analytics = build_analytics_payload(db, user_id, selected_month)

        return render_template(
            "dashboard.html",
            selected_month=selected_month,
            total_expenses=total_expenses,
            tx_count=tx_count,
            budget_status=budget_status,
            recent_transactions=recent_transactions,
            category_summary=category_summary,
            all_budgets=all_budgets,
            analytics=analytics,
        )

    @app.route("/budget/save", methods=["POST"])
    @login_required
    def save_budget():
        user_id = session["user_id"]
        month_raw = (request.form.get("month") or "").strip()
        amount_raw = (request.form.get("amount") or "").strip()

        if not MONTH_REGEX.match(month_raw):
            flash("Please select a valid month (YYYY-MM).", "danger")
            return redirect(url_for("dashboard"))

        try:
            amount = float(amount_raw)
            if not math.isfinite(amount) or amount < 0:
                flash("Budget amount must be zero or greater.", "danger")
                return redirect(url_for("dashboard", month=month_raw))
            if amount > MAX_AMOUNT:
                flash(f"Budget amount cannot exceed {format_inr(MAX_AMOUNT)}.", "danger")
                return redirect(url_for("dashboard", month=month_raw))
            amount = round(amount, 2)
        except ValueError:
            flash("Please enter a valid numeric budget amount.", "danger")
            return redirect(url_for("dashboard", month=month_raw))

        db = get_db()
        db.execute(
            """
            INSERT INTO budgets (user_id, month, amount)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, month) DO UPDATE SET amount = excluded.amount
            """,
            (user_id, month_raw, amount),
        )
        db.commit()
        flash(
            f"Monthly budget for {format_month_label(month_raw)} saved as {format_inr(amount)}.",
            "success",
        )
        return redirect(url_for("dashboard", month=month_raw))

    @app.route("/budget/delete/<int:budget_id>", methods=["POST"])
    @login_required
    def delete_budget(budget_id):
        user_id = session["user_id"]
        selected_month, _ = parse_month_param(request.form.get("current_month"))
        db = get_db()
        cur = db.execute(
            "DELETE FROM budgets WHERE id = ? AND user_id = ?", (budget_id, user_id)
        )
        db.commit()
        if cur.rowcount == 0:
            flash("Budget record not found or access denied.", "danger")
        else:
            flash("Monthly budget removed.", "info")
        return redirect(url_for("dashboard", month=selected_month))

    # ------------------------ Expense Management Routes ------------------------

    def _flash_budget_threshold_if_needed(db, user_id, month_str):
        budget_row = db.execute(
            "SELECT amount FROM budgets WHERE user_id = ? AND month = ?",
            (user_id, month_str),
        ).fetchone()
        if not budget_row:
            return
        total_row = db.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS total
            FROM expenses
            WHERE user_id = ? AND substr(expense_date, 1, 7) = ?
            """,
            (user_id, month_str),
        ).fetchone()
        status = compute_budget_status(float(total_row["total"]), float(budget_row["amount"]))
        if status["level"] == "danger":
            flash(f"{status['title']} {status['message']}", "danger")
        elif status["level"] in ("high", "warning"):
            flash(f"{status['title']} {status['message']}", "warning")

    @app.route("/expenses/add", methods=["GET", "POST"])
    @login_required
    def add_expense():
        form_data = {
            "title": "",
            "amount": "",
            "category": EXPENSE_CATEGORIES[0],
            "expense_date": date.today().isoformat(),
        }

        if request.method == "POST":
            errors, cleaned = validate_expense_form(request.form)
            form_data = {
                "title": request.form.get("title", "").strip(),
                "amount": request.form.get("amount", "").strip(),
                "category": request.form.get("category", EXPENSE_CATEGORIES[0]).strip(),
                "expense_date": request.form.get("expense_date", "").strip(),
            }
            if errors:
                for err in errors:
                    flash(err, "danger")
                return render_template("add_expense.html", form_data=form_data), 400

            user_id = session["user_id"]
            db = get_db()
            db.execute(
                """
                INSERT INTO expenses (user_id, title, amount, category, expense_date)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    cleaned["title"],
                    cleaned["amount"],
                    cleaned["category"],
                    cleaned["expense_date"],
                ),
            )
            db.commit()

            expense_month = cleaned["expense_date"][:7]
            flash(
                f"Expense '{cleaned['title']}' ({format_inr(cleaned['amount'])}) added successfully.",
                "success",
            )
            _flash_budget_threshold_if_needed(db, user_id, expense_month)
            return redirect(url_for("dashboard", month=expense_month))

        return render_template("add_expense.html", form_data=form_data)

    @app.route("/expenses/edit/<int:expense_id>", methods=["GET", "POST"])
    @login_required
    def edit_expense(expense_id):
        user_id = session["user_id"]
        db = get_db()
        expense = db.execute(
            """
            SELECT id, title, amount, category, expense_date
            FROM expenses
            WHERE id = ? AND user_id = ?
            """,
            (expense_id, user_id),
        ).fetchone()

        if expense is None:
            flash("Expense record not found or you do not have permission to edit it.", "danger")
            return redirect(url_for("dashboard"))

        next_url = request.args.get("next") or request.form.get("next") or ""

        if request.method == "POST":
            errors, cleaned = validate_expense_form(request.form)
            form_data = {
                "id": expense_id,
                "title": request.form.get("title", "").strip(),
                "amount": request.form.get("amount", "").strip(),
                "category": request.form.get("category", "").strip(),
                "expense_date": request.form.get("expense_date", "").strip(),
            }
            if errors:
                for err in errors:
                    flash(err, "danger")
                return (
                    render_template(
                        "edit_expense.html", expense=form_data, next_url=next_url
                    ),
                    400,
                )

            db.execute(
                """
                UPDATE expenses
                SET title = ?, amount = ?, category = ?, expense_date = ?
                WHERE id = ? AND user_id = ?
                """,
                (
                    cleaned["title"],
                    cleaned["amount"],
                    cleaned["category"],
                    cleaned["expense_date"],
                    expense_id,
                    user_id,
                ),
            )
            db.commit()
            expense_month = cleaned["expense_date"][:7]
            flash("Expense updated successfully.", "success")
            _flash_budget_threshold_if_needed(db, user_id, expense_month)

            if is_safe_redirect_url(next_url):
                return redirect(next_url)
            return redirect(url_for("dashboard", month=expense_month))

        return render_template("edit_expense.html", expense=expense, next_url=next_url)

    @app.route("/expenses/delete/<int:expense_id>", methods=["POST"])
    @login_required
    def delete_expense(expense_id):
        user_id = session["user_id"]
        next_url = request.form.get("next") or ""
        db = get_db()
        cur = db.execute(
            "DELETE FROM expenses WHERE id = ? AND user_id = ?",
            (expense_id, user_id),
        )
        db.commit()

        if cur.rowcount == 0:
            flash("Expense record not found or access denied.", "danger")
        else:
            flash("Expense deleted successfully.", "info")

        if is_safe_redirect_url(next_url):
            return redirect(next_url)
        return redirect(url_for("dashboard"))

    # ------------------------ Analytics API Route ------------------------

    @app.route("/api/analytics")
    @login_required
    def api_analytics():
        selected_month, is_valid = parse_month_param(request.args.get("month"))
        if not is_valid:
            return jsonify({"error": "Invalid month format. Expected YYYY-MM."}), 400
        db = get_db()
        payload = build_analytics_payload(db, session["user_id"], selected_month)
        return jsonify(payload)

    # ------------------------ Reports & CSV Export Routes ------------------------

    def _build_report_query_parts(user_id, month_filter, category_filter, search_query):
        clauses = ["user_id = ?"]
        params = [user_id]

        if month_filter != "all":
            clauses.append("substr(expense_date, 1, 7) = ?")
            params.append(month_filter)

        if category_filter != "all" and category_filter in EXPENSE_CATEGORIES:
            clauses.append("category = ?")
            params.append(category_filter)

        if search_query:
            clauses.append("LOWER(title) LIKE ?")
            params.append(f"%{search_query.lower()}%")

        return " AND ".join(clauses), params

    @app.route("/reports")
    @login_required
    def reports():
        user_id = session["user_id"]
        raw_month = (request.args.get("month") or "").strip()
        if raw_month == "all":
            month_filter = "all"
        else:
            month_filter, is_valid = parse_month_param(raw_month)
            if not is_valid and raw_month:
                flash("Invalid month filter provided. Showing current month.", "warning")

        raw_category = (request.args.get("category") or "all").strip()
        category_filter = (
            raw_category if raw_category in EXPENSE_CATEGORIES else "all"
        )
        search_query = (request.args.get("q") or "").strip()

        db = get_db()
        where_sql, params = _build_report_query_parts(
            user_id, month_filter, category_filter, search_query
        )

        transactions = db.execute(
            f"""
            SELECT id, title, amount, category, expense_date
            FROM expenses
            WHERE {where_sql}
            ORDER BY expense_date DESC, id DESC
            """,
            params,
        ).fetchall()

        total_spent = round(sum(float(t["amount"]) for t in transactions), 2)
        tx_count = len(transactions)
        avg_tx = round(total_spent / tx_count, 2) if tx_count > 0 else 0.0

        cat_rows = db.execute(
            f"""
            SELECT category, COALESCE(SUM(amount), 0) AS total, COUNT(*) AS cnt
            FROM expenses
            WHERE {where_sql}
            GROUP BY category
            ORDER BY total DESC
            """,
            params,
        ).fetchall()

        category_totals = []
        for row in cat_rows:
            cat_amt = round(float(row["total"]), 2)
            pct = round((cat_amt / total_spent) * 100, 1) if total_spent > 0 else 0.0
            category_totals.append(
                {
                    "category": row["category"],
                    "total": cat_amt,
                    "count": int(row["cnt"]),
                    "share": pct,
                    "color": CATEGORY_COLORS.get(row["category"], "#64748b"),
                }
            )

        top_category = category_totals[0]["category"] if category_totals else "N/A"

        budget_status = None
        if month_filter != "all":
            month_total_row = db.execute(
                """
                SELECT COALESCE(SUM(amount), 0) AS total
                FROM expenses
                WHERE user_id = ? AND substr(expense_date, 1, 7) = ?
                """,
                (user_id, month_filter),
            ).fetchone()
            b_row = db.execute(
                "SELECT amount FROM budgets WHERE user_id = ? AND month = ?",
                (user_id, month_filter),
            ).fetchone()
            b_amt = float(b_row["amount"]) if b_row else None
            budget_status = compute_budget_status(float(month_total_row["total"]), b_amt)

        month_rows = db.execute(
            """
            SELECT DISTINCT m FROM (
                SELECT substr(expense_date, 1, 7) AS m FROM expenses WHERE user_id = ?
                UNION
                SELECT month AS m FROM budgets WHERE user_id = ?
            )
            ORDER BY m DESC
            """,
            (user_id, user_id),
        ).fetchall()
        available_months = [r["m"] for r in month_rows if r["m"]]
        cur_m = date.today().strftime("%Y-%m")
        if cur_m not in available_months:
            available_months.insert(0, cur_m)

        return render_template(
            "reports.html",
            month_filter=month_filter,
            category_filter=category_filter,
            search_query=search_query,
            available_months=available_months,
            transactions=transactions,
            total_spent=total_spent,
            tx_count=tx_count,
            avg_tx=avg_tx,
            top_category=top_category,
            category_totals=category_totals,
            budget_status=budget_status,
        )

    @app.route("/reports/export")
    @login_required
    def export_csv():
        user_id = session["user_id"]
        raw_month = (request.args.get("month") or "").strip()
        month_filter = "all" if raw_month == "all" else parse_month_param(raw_month)[0]
        raw_category = (request.args.get("category") or "all").strip()
        category_filter = (
            raw_category if raw_category in EXPENSE_CATEGORIES else "all"
        )
        search_query = (request.args.get("q") or "").strip()

        db = get_db()
        where_sql, params = _build_report_query_parts(
            user_id, month_filter, category_filter, search_query
        )
        rows = db.execute(
            f"""
            SELECT id, title, category, amount, expense_date
            FROM expenses
            WHERE {where_sql}
            ORDER BY expense_date DESC, id DESC
            """,
            params,
        ).fetchall()

        def safe_csv_cell(val):
            s = str(val)
            if s.startswith(("=", "+", "-", "@", "\t", "\r")):
                return "'" + s
            return s

        output = io.StringIO()
        output.write("\ufeff")
        writer = csv.writer(output)
        writer.writerow(["ID", "Title", "Category", "Amount (INR)", "Currency", "Expense Date"])

        total = 0.0
        for r in rows:
            amt = round(float(r["amount"]), 2)
            total += amt
            writer.writerow(
                [
                    r["id"],
                    safe_csv_cell(r["title"]),
                    safe_csv_cell(r["category"]),
                    f"{amt:.2f}",
                    "INR",
                    r["expense_date"],
                ]
            )

        writer.writerow([])
        writer.writerow(["Total Transactions", len(rows), "Total Amount (INR)", f"{total:.2f}", "INR", ""])

        scope_label = "all_months" if month_filter == "all" else month_filter
        filename = f"student_expenses_{scope_label}.csv"
        return Response(
            output.getvalue(),
            mimetype="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    # ------------------------ Profile Route ------------------------

    @app.route("/profile", methods=["GET", "POST"])
    @login_required
    def profile():
        user_id = session["user_id"]
        db = get_db()
        user = db.execute(
            "SELECT id, name, email, password_hash FROM users WHERE id = ?", (user_id,)
        ).fetchone()

        if user is None:
            session.clear()
            flash("User account not found. Please log in again.", "danger")
            return redirect(url_for("login"))

        if request.method == "POST":
            action = request.form.get("action") or "update_profile"

            if action == "update_profile":
                name = (request.form.get("name") or "").strip()
                email = (request.form.get("email") or "").strip().lower()
                errors = []
                if len(name) < 2 or len(name) > 80:
                    errors.append("Full name must be between 2 and 80 characters.")
                if not email or not EMAIL_REGEX.match(email) or len(email) > 120:
                    errors.append("Please enter a valid email address.")

                if not errors:
                    conflict = db.execute(
                        "SELECT id FROM users WHERE email = ? AND id != ?",
                        (email, user_id),
                    ).fetchone()
                    if conflict:
                        errors.append("Another account already uses this email address.")

                if errors:
                    for err in errors:
                        flash(err, "danger")
                else:
                    db.execute(
                        "UPDATE users SET name = ?, email = ? WHERE id = ?",
                        (name, email, user_id),
                    )
                    db.commit()
                    session["user_name"] = name
                    session["user_email"] = email
                    flash("Profile information updated successfully.", "success")
                    return redirect(url_for("profile"))

            elif action == "change_password":
                current_pw = request.form.get("current_password") or ""
                new_pw = request.form.get("new_password") or ""
                confirm_pw = request.form.get("confirm_password") or ""

                errors = []
                if not check_password_hash(user["password_hash"], current_pw):
                    errors.append("Current password is incorrect.")
                if len(new_pw) < 6:
                    errors.append("New password must be at least 6 characters long.")
                if new_pw != confirm_pw:
                    errors.append("New passwords do not match.")

                if errors:
                    for err in errors:
                        flash(err, "danger")
                else:
                    db.execute(
                        "UPDATE users SET password_hash = ? WHERE id = ?",
                        (generate_password_hash(new_pw), user_id),
                    )
                    db.commit()
                    flash("Password updated successfully.", "success")
                    return redirect(url_for("profile"))

        stats = db.execute(
            """
            SELECT COUNT(*) AS total_tx, COALESCE(SUM(amount), 0) AS total_spent
            FROM expenses
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()
        budget_count = db.execute(
            "SELECT COUNT(*) AS cnt FROM budgets WHERE user_id = ?", (user_id,)
        ).fetchone()["cnt"]

        return render_template(
            "profile.html",
            user=user,
            stats={
                "total_tx": int(stats["total_tx"]),
                "total_spent": round(float(stats["total_spent"]), 2),
                "budget_count": int(budget_count),
            },
        )

    # ------------------------ Error Handlers ------------------------

    @app.route("/favicon.ico")
    def favicon():
        return Response(status=204)

    @app.errorhandler(403)
    def forbidden_error(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Forbidden"}), 403
        flash("Security validation failed (403). Please try submitting the form again.", "danger")
        if "user_id" in session:
            return redirect(url_for("dashboard"))
        return redirect(url_for("login"))

    @app.errorhandler(404)
    def not_found_error(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Not found"}), 404
        if request.path == "/favicon.ico" or request.path.startswith("/static/"):
            return Response("Not found", status=404)
        flash("The requested page was not found.", "warning")
        if "user_id" in session:
            return redirect(url_for("dashboard"))
        return redirect(url_for("login"))

    return app


app = create_app(seed_db=False)

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
