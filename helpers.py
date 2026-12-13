"""
MenuEngine AI — CS50x Final Project
Author: Ahmad Hesham Haggag

AI Attribution:
Google Gemini was used as a development assistant during the creation of this file
to help structure Flask routes, SQLite schema queries, CSV validation logic,
Pydantic structured-output schemas, and debugging/deployment troubleshooting
in accordance with CS50x's Academic Honesty Policy.
"""

from functools import wraps
from flask import redirect, session


def login_required(f):
    """Decorate routes to require login."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get("user_id") is None:
            return redirect("/login")
        return f(*args, **kwargs)
    return decorated_function


def format_currency(value, currency="USD"):
    """Format a number as currency for Jinja templates."""
    symbols = {
        "USD": "$",
        "QAR": "QAR ",
        "MYR": "RM ",
        "EUR": "€",
        "GBP": "£",
        "SAR": "SAR ",
    }
    symbol = symbols.get(currency, f"{currency} ")
    try:
        return f"{symbol}{float(value):,.2f}"
    except (TypeError, ValueError):
        return f"{symbol}0.00"


def get_data_counts(db, user_id):
    """Return row counts for each dataset so /import can show setup progress."""
    ingredients = db.execute(
        "SELECT COUNT(*) AS n FROM ingredients WHERE user_id = ?", user_id
    )[0]["n"]

    menu_items = db.execute(
        "SELECT COUNT(*) AS n FROM menu_items WHERE user_id = ? AND is_active = 1",
        user_id,
    )[0]["n"]

    recipes = db.execute(
        """
        SELECT COUNT(*) AS n
        FROM recipes r
        JOIN menu_items m ON r.menu_item_id = m.id
        WHERE m.user_id = ?
        """,
        user_id,
    )[0]["n"]

    sales = db.execute(
        "SELECT COUNT(*) AS n FROM sales_logs WHERE user_id = ?", user_id
    )[0]["n"]

    return {
        "ingredients": ingredients,
        "menu_items": menu_items,
        "recipes": recipes,
        "sales": sales,
    }


def get_menu_data(db, user_id, start_date=None, end_date=None):
    """Fetch menu items with aggregated food costs and units sold."""
    if start_date and end_date:
        date_clause = "AND period_start >= ? AND period_end <= ?"
        params = [user_id, start_date, end_date, user_id]
    else:
        date_clause = ""
        params = [user_id, user_id]

    query = f"""
        SELECT
            m.id,
            m.name,
            m.category,
            m.current_price,
            m.description,
            COALESCE(c.food_cost, 0) AS food_cost,
            COALESCE(c.ingredient_count, 0) AS ingredient_count,
            COALESCE(s.units_sold, 0) AS units_sold
        FROM menu_items m
        LEFT JOIN (
            SELECT
                r.menu_item_id,
                SUM(r.quantity * i.unit_cost) AS food_cost,
                COUNT(r.id) AS ingredient_count
            FROM recipes r
            JOIN ingredients i ON r.ingredient_id = i.id
            GROUP BY r.menu_item_id
        ) c ON m.id = c.menu_item_id
        LEFT JOIN (
            SELECT
                menu_item_id,
                SUM(units_sold) AS units_sold
            FROM sales_logs
            WHERE user_id = ?
              {date_clause}
            GROUP BY menu_item_id
        ) s ON m.id = s.menu_item_id
        WHERE m.user_id = ? AND m.is_active = 1
        ORDER BY m.category, m.name;
    """

    return db.execute(query, *params)
