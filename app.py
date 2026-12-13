"""
MenuEngine AI — CS50x Final Project
Author: Ahmad Hesham Haggag

AI Attribution:
Google Gemini was used as a development assistant during the creation of this file
to help structure Flask routes, SQLite schema queries, CSV validation logic,
Pydantic structured-output schemas, and debugging/deployment troubleshooting
in accordance with CS50x's Academic Honesty Policy.
"""

# AI Attribution: Developed with assistance from Google Gemini for Flask route structure,
# session management, CSV export formatting, and Render deployment configuration.

import csv
import io
import json
import os
from dotenv import load_dotenv
from cs50 import SQL
from flask import (
    Flask,
    Response,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
)
from werkzeug.security import check_password_hash, generate_password_hash

from ai_advisor import generate_menu_recommendations
from csv_helpers import (
    import_ingredients_csv,
    import_menu_csv,
    import_recipes_csv,
    import_sales_csv,
    get_import_status,
)
from engine import calculate_menu_engineering
from helpers import (
    format_currency,
    get_data_counts,
    get_menu_data,
    login_required,
)

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "cs50-menu-engineering-dev-key")

# Custom Jinja filter: {{ item.current_price | money(currency) }}
app.jinja_env.filters["money"] = format_currency

db = SQL("sqlite:///app.db")

IMPORTERS = {
    "ingredients": import_ingredients_csv,
    "menu": import_menu_csv,
    "recipes": import_recipes_csv,
    "sales": import_sales_csv,
}

SAMPLE_FILES = {"ingredients.csv", "menu.csv", "recipes.csv", "sales.csv"}


@app.after_request
def after_request(response):
    """Ensure responses aren't cached during development."""
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Expires"] = 0
    response.headers["Pragma"] = "no-cache"
    return response


# --- Authentication ---

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirmation = request.form.get("confirmation", "")
        currency = request.form.get("currency", "USD").strip().upper()
        raw_target = request.form.get("target_fc_pct", "30").strip()

        if not username:
            flash("Please enter a username.", "warning")
            return redirect("/register")
        if not password or password != confirmation:
            flash("Passwords must match and cannot be blank.", "warning")
            return redirect("/register")

        try:
            target_fc_pct = float(raw_target)
            if not (5 <= target_fc_pct <= 80):
                raise ValueError
        except ValueError:
            flash("Target food cost % must be between 5 and 80.", "warning")
            return redirect("/register")

        existing = db.execute("SELECT id FROM users WHERE username = ?", username)
        if len(existing) != 0:
            flash("That username is already taken.", "danger")
            return redirect("/register")

        pw_hash = generate_password_hash(password)
        user_id = db.execute(
            """
            INSERT INTO users (username, hash, currency, target_fc_pct)
            VALUES (?, ?, ?, ?)
            """,
            username,
            pw_hash,
            currency,
            target_fc_pct,
        )

        session["user_id"] = user_id
        session["username"] = username
        session["currency"] = currency
        flash("Account created! Start by uploading your CSV files or loading sample data.", "success")
        return redirect("/import")

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    session.clear()

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            flash("Please enter both username and password.", "warning")
            return redirect("/login")

        rows = db.execute("SELECT * FROM users WHERE username = ?", username)
        if len(rows) != 1 or not check_password_hash(rows[0]["hash"], password):
            flash("Invalid username or password.", "danger")
            return redirect("/login")

        session["user_id"] = rows[0]["id"]
        session["username"] = rows[0]["username"]
        session["currency"] = rows[0]["currency"]
        return redirect("/")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


# --- Dashboard ---

@app.route("/")
@login_required
def dashboard():
    user_id = session["user_id"]
    start_date = request.args.get("start_date") or None
    end_date = request.args.get("end_date") or None

    user = db.execute(
        "SELECT currency, target_fc_pct FROM users WHERE id = ?", user_id
    )[0]
    rows = get_menu_data(db, user_id, start_date, end_date)
    analysis = calculate_menu_engineering(rows)

    revisions = db.execute(
        """
        SELECT id, period_label, target_fc_pct, status, created_at
        FROM menu_revisions
        WHERE user_id = ?
        ORDER BY created_at DESC
        LIMIT 10
        """,
        user_id,
    )

    return render_template(
        "dashboard.html",
        analysis=analysis,
        currency=user["currency"],
        target_fc_pct=user["target_fc_pct"],
        start_date=start_date or "",
        end_date=end_date or "",
        revisions=revisions,
    )


# --- CSV Import & Sample Data ---

@app.route("/import")
@login_required
def import_page():
    counts = get_data_counts(db, session["user_id"])
    status = get_import_status(db, session["user_id"])
    return render_template("import.html", counts=counts)


@app.route("/import/<dataset>", methods=["POST"])
@login_required
def upload_csv(dataset):
    importer = IMPORTERS.get(dataset)
    if not importer:
        flash("Unknown dataset type.", "danger")
        return redirect("/import")

    uploaded_file = request.files.get("file")
    if not uploaded_file or not uploaded_file.filename.lower().endswith(".csv"):
        flash("Please choose a valid .csv file.", "warning")
        return redirect("/import")

    result = importer(db, session["user_id"], uploaded_file.stream)

    if result["error"]:
        flash(result["error"], "danger")
    else:
        flash(f"Imported {result['imported']} {dataset} rows.", "success")
        for warning in result["warnings"][:5]:
            flash(warning, "warning")
        if len(result["warnings"]) > 5:
            flash(f"...and {len(result['warnings']) - 5} more warnings.", "warning")

    return redirect("/import")


@app.route("/import/sample", methods=["POST"])
@login_required
def load_sample_data():
    sample_dir = os.path.join(app.root_path, "uploads", "sample_data")

    steps = [
        ("ingredients", "ingredients.csv", import_ingredients_csv),
        ("menu", "menu.csv", import_menu_csv),
        ("recipes", "recipes.csv", import_recipes_csv),
        ("sales", "sales.csv", import_sales_csv),
    ]

    summary = []
    for label, filename, importer in steps:
        filepath = os.path.join(sample_dir, filename)
        try:
            with open(filepath, "rb") as f:
                result = importer(db, session["user_id"], f)
        except FileNotFoundError:
            flash(f"Missing sample file: uploads/sample_data/{filename}", "danger")
            return redirect("/import")

        if result["error"]:
            flash(f"Error in {filename}: {result['error']}", "danger")
            return redirect("/import")

        summary.append(f"{result['imported']} {label}")

    flash("Loaded sample data: " + ", ".join(summary) + ".", "success")
    return redirect("/")


@app.route("/download-sample/<filename>")
@login_required
def download_sample(filename):
    if filename not in SAMPLE_FILES:
        flash("Template not found.", "danger")
        return redirect("/import")

    sample_dir = os.path.join(app.root_path, "uploads", "sample_data")
    return send_from_directory(sample_dir, filename, as_attachment=True)


# --- AI Optimization, Review & Updated Menu ---

@app.route("/optimize", methods=["POST"])
@login_required
def optimize_menu():
    user_id = session["user_id"]
    start_date = request.form.get("start_date") or None
    end_date = request.form.get("end_date") or None

    user = db.execute(
        "SELECT currency, target_fc_pct FROM users WHERE id = ?", user_id
    )[0]
    try:
        target_fc_pct = float(request.form.get("target_fc_pct") or user["target_fc_pct"])
    except ValueError:
        target_fc_pct = user["target_fc_pct"]

    rows = get_menu_data(db, user_id, start_date, end_date)
    if not rows:
        flash("Import your menu, recipes, and sales before running optimization.", "warning")
        return redirect("/import")

    analysis = calculate_menu_engineering(rows)

    try:
        updated_menu = generate_menu_recommendations(
            analysis,
            target_fc_pct=target_fc_pct,
            currency=user["currency"],
        )
    except Exception as e:
        flash(f"AI optimization failed: {e}", "danger")
        return redirect("/")

    period_label = f"{start_date} to {end_date}" if (start_date and end_date) else "All Sales"

    rev_id = db.execute(
        """
        INSERT INTO menu_revisions
            (user_id, period_label, target_fc_pct, analysis_json, updated_menu_json, status)
        VALUES (?, ?, ?, ?, ?, 'draft')
        """,
        user_id,
        period_label,
        target_fc_pct,
        json.dumps(analysis),
        json.dumps(updated_menu),
    )

    flash("AI menu optimization draft created! Review and adjust before publishing.", "success")
    return redirect(f"/review/{rev_id}")


@app.route("/review/<int:rev_id>", methods=["GET", "POST"])
@login_required
def review_revision(rev_id):
    user_id = session["user_id"]
    rows = db.execute(
        "SELECT * FROM menu_revisions WHERE id = ? AND user_id = ?",
        rev_id,
        user_id,
    )
    if not rows:
        flash("Revision not found.", "danger")
        return redirect("/")

    revision = rows[0]
    updated_menu = json.loads(revision["updated_menu_json"])
    currency = session.get("currency", "USD")

    if request.method == "POST":
        projected_rev = 0.0
        projected_cost = 0.0

        for category, items in updated_menu["categories"].items():
            for item in items:
                iid = str(item["id"])
                try:
                    new_price = round(float(request.form.get(f"price_{iid}", item["recommended_price"])), 2)
                    if new_price <= 0:
                        new_price = item["recommended_price"]
                except ValueError:
                    new_price = item["recommended_price"]

                try:
                    order = int(request.form.get(f"order_{iid}", item["display_order"]))
                except ValueError:
                    order = item["display_order"]

                placement = request.form.get(f"placement_{iid}", item["placement"])
                desc = request.form.get(f"desc_{iid}", item["updated_description"]).strip()
                approved = request.form.get(f"approved_{iid}") == "on"

                food_cost = item["food_cost"]
                old_price = item["current_price"]
                item["recommended_price"] = new_price
                item["display_order"] = order
                item["placement"] = placement
                item["updated_description"] = desc
                item["approved"] = approved
                item["projected_cm"] = round(new_price - food_cost, 2)
                item["projected_fc_pct"] = round((food_cost / new_price * 100.0), 1) if new_price > 0 else 0.0
                item["price_diff"] = round(new_price - old_price, 2)
                item["price_diff_pct"] = round((item["price_diff"] / old_price * 100.0), 1) if old_price > 0 else 0.0

                if approved:
                    projected_rev += new_price * item["units_sold"]
                    projected_cost += food_cost * item["units_sold"]

            items.sort(key=lambda x: (x["display_order"], x["name"]))

        updated_menu["projected_summary"]["projected_revenue"] = round(projected_rev, 2)
        updated_menu["projected_summary"]["projected_gross_profit"] = round(projected_rev - projected_cost, 2)
        updated_menu["projected_summary"]["projected_fc_pct"] = (
            round((projected_cost / projected_rev * 100.0), 1) if projected_rev > 0 else 0.0
        )

        action = request.form.get("action", "save")
        new_status = "published" if action == "publish" else revision["status"]

        db.execute(
            "UPDATE menu_revisions SET updated_menu_json = ?, status = ? WHERE id = ?",
            json.dumps(updated_menu),
            new_status,
            rev_id,
        )

        if action == "publish":
            flash("Updated menu published!", "success")
            return redirect(f"/updated-menu/{rev_id}")

        flash("Changes saved to draft.", "success")
        return redirect(f"/review/{rev_id}")

    return render_template(
        "review.html",
        revision=revision,
        updated_menu=updated_menu,
        currency=currency,
    )


@app.route("/updated-menu/<int:rev_id>")
@login_required
def updated_menu_view(rev_id):
    rows = db.execute(
        "SELECT * FROM menu_revisions WHERE id = ? AND user_id = ?",
        rev_id,
        session["user_id"],
    )
    if not rows:
        flash("Menu revision not found.", "danger")
        return redirect("/")

    revision = rows[0]
    updated_menu = json.loads(revision["updated_menu_json"])
    currency = session.get("currency", "USD")

    return render_template(
        "updated_menu.html",
        revision=revision,
        updated_menu=updated_menu,
        currency=currency,
    )
@app.route("/updated-menu/<int:rev_id>/export")
@login_required
def export_updated_menu_csv(rev_id):
    rows = db.execute(
        "SELECT * FROM menu_revisions WHERE id = ? AND user_id = ?",
        rev_id,
        session["user_id"],
    )
    if not rows:
        flash("Menu revision not found.", "danger")
        return redirect("/")

    updated_menu = json.loads(rows[0]["updated_menu_json"])

    output = io.StringIO()
    output.write("\ufeff")  # UTF-8 BOM so Excel opens cleanly without garbled symbols
    writer = csv.writer(output)

    writer.writerow([
        "category",
        "display_order",
        "name",
        "current_price",
        "recommended_price",
        "food_cost",
        "projected_fc_pct",
        "projected_cm",
        "quadrant",
        "placement",
        "action_tag",
        "updated_description",
    ])

    for category, items in updated_menu["categories"].items():
        for item in items:
            if not item.get("approved"):
                continue
            writer.writerow([
                category,
                item["display_order"],
                item["name"],
                f"{item['current_price']:.2f}",
                f"{item['recommended_price']:.2f}",
                f"{item['food_cost']:.2f}",
                item["projected_fc_pct"],
                f"{item['projected_cm']:.2f}",
                item["quadrant"],
                item["placement"],
                item["action_tag"],
                item["updated_description"],
            ])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=updated_menu_rev_{rev_id}.csv"
        },
    )
