"""
MenuEngine AI — CS50x Final Project
Author: Ahmad Hesham Haggag

AI Attribution:
Google Gemini was used as a development assistant during the creation of this file
to help structure Flask routes, SQLite schema queries, CSV validation logic,
Pydantic structured-output schemas, and debugging/deployment troubleshooting
in accordance with CS50x's Academic Honesty Policy.
"""

# AI Attribution: Developed with assistance from Google Gemini for structuring the
# Kasavana & Smith menu engineering matrix calculations and quadrant classification.

from collections import defaultdict


def calculate_menu_engineering(items):
    """
    Calculate Menu Engineering metrics grouped by category.

    Expected input: list of dicts from SQL query joining menu_items,
    recipes/ingredients, and sales_logs:
    [
        {
            "id": 1,
            "name": "Classic Beef Burger",
            "category": "Mains",
            "current_price": 12.00,
            "description": "...",
            "food_cost": 4.89,          # SUM(r.quantity * i.unit_cost)
            "ingredient_count": 4,      # COUNT(r.id) to flag missing recipes
            "units_sold": 420
        },
        ...
    ]
    """
    grouped = defaultdict(list)
    for item in items:
        grouped[item["category"]].append(item)

    categories_output = {}
    overall_revenue = 0.0
    overall_food_cost = 0.0
    overall_units = 0

    for category, cat_items in grouped.items():
        enriched = []
        cat_total_units = 0
        cat_total_cm = 0.0
        cat_total_rev = 0.0
        cat_total_cost = 0.0

        for item in cat_items:
            price = float(item["current_price"])
            food_cost = float(item["food_cost"] or 0.0)
            units = int(item["units_sold"] or 0)
            missing_recipe = int(item.get("ingredient_count", 0)) == 0

            cm = price - food_cost
            fc_pct = (food_cost / price * 100.0) if price > 0 else 0.0
            revenue = price * units
            total_cost = food_cost * units
            total_cm = cm * units

            cat_total_units += units
            cat_total_cm += total_cm
            cat_total_rev += revenue
            cat_total_cost += total_cost

            enriched.append({
                "id": item["id"],
                "name": item["name"],
                "category": category,
                "description": item.get("description", ""),
                "current_price": round(price, 2),
                "food_cost": round(food_cost, 2),
                "food_cost_pct": round(fc_pct, 1),
                "contribution_margin": round(cm, 2),
                "units_sold": units,
                "revenue": round(revenue, 2),
                "total_cm": round(total_cm, 2),
                "missing_recipe": missing_recipe,
            })

        overall_revenue += cat_total_rev
        overall_food_cost += cat_total_cost
        overall_units += cat_total_units

        # Category benchmarks (Kasavana & Smith)
        num_items = len(enriched)
        pop_benchmark = (100.0 / num_items) * 0.70 if num_items > 0 else 0.0
        avg_cm = (cat_total_cm / cat_total_units) if cat_total_units > 0 else 0.0

        for row in enriched:
            menu_mix_pct = (
                (row["units_sold"] / cat_total_units) * 100.0
                if cat_total_units > 0
                else 0.0
            )
            high_profit = row["contribution_margin"] >= avg_cm
            high_pop = menu_mix_pct >= pop_benchmark

            if cat_total_units == 0:
                quadrant = "No Sales"
            elif high_profit and high_pop:
                quadrant = "Star"
            elif not high_profit and high_pop:
                quadrant = "Plowhorse"
            elif high_profit and not high_pop:
                quadrant = "Puzzle"
            else:
                quadrant = "Dog"

            row["menu_mix_pct"] = round(menu_mix_pct, 1)
            row["profitability"] = "High" if high_profit else "Low"
            row["popularity"] = "High" if high_pop else "Low"
            row["quadrant"] = quadrant

        categories_output[category] = {
            "benchmarks": {
                "avg_cm": round(avg_cm, 2),
                "popularity_threshold_pct": round(pop_benchmark, 1),
                "total_units": cat_total_units,
                "total_revenue": round(cat_total_rev, 2),
                "category_fc_pct": round(
                    (cat_total_cost / cat_total_rev * 100.0) if cat_total_rev > 0 else 0.0,
                    1,
                ),
            },
            "items": enriched,
        }

    overall_fc_pct = (
        (overall_food_cost / overall_revenue * 100.0) if overall_revenue > 0 else 0.0
    )

    return {
        "summary": {
            "total_revenue": round(overall_revenue, 2),
            "total_food_cost": round(overall_food_cost, 2),
            "gross_profit": round(overall_revenue - overall_food_cost, 2),
            "overall_fc_pct": round(overall_fc_pct, 1),
            "total_units": overall_units,
        },
        "categories": categories_output,
    }
