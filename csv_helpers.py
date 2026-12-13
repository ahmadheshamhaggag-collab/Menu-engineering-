"""
MenuEngine AI — CS50x Final Project
Author: Ahmad Hesham Haggag

AI Attribution:
Google Gemini was used as a development assistant during the creation of this file
to help structure Flask routes, SQLite schema queries, CSV validation logic,
Pydantic structured-output schemas, and debugging/deployment troubleshooting
in accordance with CS50x's Academic Honesty Policy.
"""

# AI Attribution: Developed with assistance from Google Gemini for UTF-8 BOM handling,
# relational foreign-key validation, and SQLite upsert logic.

import csv
import io
from datetime import datetime


def _read_csv(file_stream, required_columns):
    """
    Decode a binary CSV stream, normalize column headers to lowercase,
    and verify all required columns exist.
    """
    try:
        raw_bytes = file_stream.read()
        text = raw_bytes.decode("utf-8-sig")  # strips Excel BOM if present
    except UnicodeDecodeError:
        return None, "File must be UTF-8 encoded CSV."

    if not text.strip():
        return None, "Uploaded CSV file is empty."

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return None, "CSV file is missing a header row."

    # Normalize headers (strip spaces + lowercase)
    reader.fieldnames = [col.strip().lower() for col in reader.fieldnames]
    missing = [col for col in required_columns if col not in reader.fieldnames]
    if missing:
        return None, f"Missing required columns: {', '.join(missing)}"

    return list(reader), None


def import_ingredients_csv(db, user_id, file_stream):
    """Step 1: Import or update shared ingredients (name, unit, unit_cost)."""
    rows, error = _read_csv(file_stream, ["name", "unit", "unit_cost"])
    if error:
        return {"imported": 0, "warnings": [], "error": error}

    imported = 0
    warnings = []

    for idx, row in enumerate(rows, start=2):  # Row 2 matches Excel line numbers
        name = (row.get("name") or "").strip()
        unit = (row.get("unit") or "").strip().lower()
        raw_cost = (row.get("unit_cost") or "").strip()

        if not name or not unit:
            warnings.append(f"Row {idx}: skipped (missing name or unit).")
            continue

        try:
            unit_cost = float(raw_cost)
            if unit_cost < 0:
                raise ValueError
        except ValueError:
            warnings.append(f"Row {idx} ({name}): invalid unit_cost '{raw_cost}'.")
            continue

        db.execute(
            """
            INSERT INTO ingredients (user_id, name, unit, unit_cost)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id, name) DO UPDATE SET
                unit = excluded.unit,
                unit_cost = excluded.unit_cost,
                updated_at = CURRENT_TIMESTAMP
            """,
            user_id, name, unit, unit_cost,
        )
        imported += 1

    return {"imported": imported, "warnings": warnings, "error": None}


def import_menu_csv(db, user_id, file_stream):
    """Step 2: Import or update menu items (name, category, current_price, description)."""
    rows, error = _read_csv(file_stream, ["name", "category", "current_price"])
    if error:
        return {"imported": 0, "warnings": [], "error": error}

    imported = 0
    warnings = []

    for idx, row in enumerate(rows, start=2):
        name = (row.get("name") or "").strip()
        category = (row.get("category") or "").strip()
        raw_price = (row.get("current_price") or "").strip()
        description = (row.get("description") or "").strip()

        if not name or not category:
            warnings.append(f"Row {idx}: skipped (missing name or category).")
            continue

        try:
            price = float(raw_price)
            if price <= 0:
                raise ValueError
        except ValueError:
            warnings.append(f"Row {idx} ({name}): price must be greater than 0.")
            continue

        db.execute(
            """
            INSERT INTO menu_items (user_id, name, category, current_price, description)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(user_id, name) DO UPDATE SET
                category = excluded.category,
                current_price = excluded.current_price,
                description = excluded.description,
                is_active = 1
            """,
            user_id, name, category, price, description,
        )
        imported += 1

    return {"imported": imported, "warnings": warnings, "error": None}


def import_recipes_csv(db, user_id, file_stream):
    """Step 3: Import cost sheets linking menu items to shared ingredients."""
    rows, error = _read_csv(
        file_stream, ["menu_item_name", "ingredient_name", "quantity"]
    )
    if error:
        return {"imported": 0, "warnings": [], "error": error}

    # Build case-insensitive lookup maps once (avoids querying inside the loop)
    menu_rows = db.execute(
        "SELECT id, name FROM menu_items WHERE user_id = ?", user_id
    )
    ing_rows = db.execute(
        "SELECT id, name FROM ingredients WHERE user_id = ?", user_id
    )

    menu_map = {r["name"].strip().lower(): r["id"] for r in menu_rows}
    ing_map = {r["name"].strip().lower(): r["id"] for r in ing_rows}

    imported = 0
    warnings = []

    for idx, row in enumerate(rows, start=2):
        item_name = (row.get("menu_item_name") or "").strip()
        ing_name = (row.get("ingredient_name") or "").strip()
        raw_qty = (row.get("quantity") or "").strip()

        menu_item_id = menu_map.get(item_name.lower())
        ingredient_id = ing_map.get(ing_name.lower())

        if not menu_item_id:
            warnings.append(f"Row {idx}: menu item '{item_name}' not found.")
            continue
        if not ingredient_id:
            warnings.append(f"Row {idx}: ingredient '{ing_name}' not found.")
            continue

        try:
            quantity = float(raw_qty)
            if quantity <= 0:
                raise ValueError
        except ValueError:
            warnings.append(
                f"Row {idx} ({item_name} / {ing_name}): quantity must be greater than 0."
            )
            continue

        db.execute(
            """
            INSERT INTO recipes (menu_item_id, ingredient_id, quantity)
            VALUES (?, ?, ?)
            ON CONFLICT(menu_item_id, ingredient_id) DO UPDATE SET
                quantity = excluded.quantity
            """,
            menu_item_id, ingredient_id, quantity,
        )
        imported += 1

    return {"imported": imported, "warnings": warnings, "error": None}


def import_sales_csv(db, user_id, file_stream):
    """Step 4: Import sales log (menu_item_name, units_sold, period_start, period_end)."""
    rows, error = _read_csv(
        file_stream, ["menu_item_name", "units_sold", "period_start", "period_end"]
    )
    if error:
        return {"imported": 0, "warnings": [], "error": error}

    menu_rows = db.execute(
        "SELECT id, name FROM menu_items WHERE user_id = ?", user_id
    )
    menu_map = {r["name"].strip().lower(): r["id"] for r in menu_rows}

    imported = 0
    warnings = []

    for idx, row in enumerate(rows, start=2):
        item_name = (row.get("menu_item_name") or "").strip()
        raw_units = (row.get("units_sold") or "").strip()
        start_str = (row.get("period_start") or "").strip()
        end_str = (row.get("period_end") or "").strip()

        menu_item_id = menu_map.get(item_name.lower())
        if not menu_item_id:
            warnings.append(f"Row {idx}: menu item '{item_name}' not found.")
            continue

        try:
            units_sold = int(raw_units)
            if units_sold < 0:
                raise ValueError
        except ValueError:
            warnings.append(f"Row {idx} ({item_name}): units_sold must be a whole number.")
            continue

        try:
            start_dt = datetime.strptime(start_str, "%Y-%m-%d")
            end_dt = datetime.strptime(end_str, "%Y-%m-%d")
            if end_dt < start_dt:
                raise ValueError
        except ValueError:
            warnings.append(
                f"Row {idx} ({item_name}): dates must be YYYY-MM-DD with period_end >= period_start."
            )
            continue

        # Update existing log for the same item + date range to avoid double-counting on re-upload
        existing = db.execute(
            """
            SELECT id FROM sales_logs
            WHERE user_id = ? AND menu_item_id = ?
              AND period_start = ? AND period_end = ?
            """,
            user_id, menu_item_id, start_str, end_str,
        )

        if existing:
            db.execute(
                """
                UPDATE sales_logs
                SET units_sold = ?, uploaded_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                units_sold, existing[0]["id"],
            )
        else:
            db.execute(
                """
                INSERT INTO sales_logs (user_id, menu_item_id, units_sold, period_start, period_end)
                VALUES (?, ?, ?, ?, ?)
                """,
                user_id, menu_item_id, units_sold, start_str, end_str,
            )
        imported += 1

    return {"imported": imported, "warnings": warnings, "error": None}


def get_import_status(db, user_id):
    """Return current row counts for each upload step to guide import.html."""
    ing_count = db.execute(
        "SELECT COUNT(*) AS n FROM ingredients WHERE user_id = ?", user_id
    )[0]["n"]
    menu_count = db.execute(
        "SELECT COUNT(*) AS n FROM menu_items WHERE user_id = ?", user_id
    )[0]["n"]
    recipe_count = db.execute(
        """
        SELECT COUNT(*) AS n
        FROM recipes r
        JOIN menu_items m ON r.menu_item_id = m.id
        WHERE m.user_id = ?
        """,
        user_id,
    )[0]["n"]
    sales_count = db.execute(
        "SELECT COUNT(*) AS n FROM sales_logs WHERE user_id = ?", user_id
    )[0]["n"]

    return {
        "ingredients": ing_count,
        "menu_items": menu_count,
        "recipes": recipe_count,
        "sales_logs": sales_count,
        "ready_for_recipes": ing_count > 0 and menu_count > 0,
        "ready_for_sales": menu_count > 0,
    }
