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
# google-genai client call, Pydantic response schema validation, and error handling.

from dotenv import load_dotenv
load_dotenv()
import json
import os
import time
from typing import Literal
from google import genai
from google.genai import types
from pydantic import BaseModel, Field


# --- Structured Output Schema (kept flat for fast, reliable JSON decoding) ---

class ItemRecommendation(BaseModel):
    item_id: int = Field(description="Exact menu item ID from the input JSON.")
    category: str = Field(description="Exact menu category from the input JSON.")
    recommended_price: float = Field(
        description="Suggested new menu price using clean psychological pricing (e.g., .00, .50, .90)."
    )
    placement: Literal[
        "Highlight Box",
        "Anchor",
        "Standard",
        "Demote",
        "Consider Removing",
    ] = Field(description="Visual positioning strategy on the updated menu.")
    display_order: int = Field(
        description="Display position within its category (1 = top of category)."
    )
    action_tag: Literal[
        "Keep & Promote",
        "Increase Price",
        "Re-engineer Cost",
        "Reposition & Upsell",
        "Remove or Replace",
    ] = Field(description="Short operational action label for the manager.")
    rationale: str = Field(
        description="One concise sentence explaining why this price and placement fit the item's quadrant and cost."
    )
    updated_description: str = Field(
        description="Polished, appetizing 1-sentence menu description suitable for the printed menu."
    )


class MenuOptimizationPlan(BaseModel):
    executive_summary: str = Field(
        description="2-3 sentence overview of the main margin leaks and highest-impact changes."
    )
    category_notes: list[str] = Field(
        description="One brief menu-layout tip per category (e.g., 'Mains: place Truffle Wagyu first as a price anchor')."
    )
    recommendations: list[ItemRecommendation] = Field(
        description="One recommendation for every active menu item in the input."
    )


SYSTEM_INSTRUCTION = """
You are a senior F&B Menu Engineering consultant advising a restaurant operations manager.
You receive deterministic Kasavana & Smith Menu Engineering metrics (food cost, contribution margin, menu mix %, quadrant) grouped by category.

Apply these rules strictly:
1. Return one recommendation for EVERY item in the input, preserving its exact `item_id` and `category`.
2. Pricing discipline:
   - Stars (High Margin, High Popularity): Protect popularity. Keep price steady or test small +3% to +7% increases only if food_cost_pct exceeds the target.
   - Plowhorses (Low Margin, High Popularity): Recommend modest +5% to +12% price increases and/or note portion/cost re-engineering. Never hike prices drastically (>20%) in one step.
   - Puzzles (High Margin, Low Popularity): Keep or slightly trim price; focus on stronger placement ('Highlight Box' or 'Anchor') and a more appetizing description.
   - Dogs (Low Margin, Low Popularity): Mark as 'Demote' or 'Consider Removing', or re-price toward target food cost %.
   - Never set `recommended_price` below `food_cost`. Use realistic restaurant price endings (.00, .50, .90, .95).
3. Menu positioning (`display_order` starting at 1 per category):
   - Place high-margin Anchors and Stars/Puzzles in prime top spots (1, 2).
   - Place Plowhorses and Dogs lower in the category list.
4. Descriptions:
   - Keep them concise (10-18 words), sensory, and faithful to the item's existing name and description—do not invent unrelated ingredients.
5. If an item has `missing_recipe: true`, keep its current price unchanged and note in `rationale` that its recipe cost sheet is missing.
"""


def generate_menu_recommendations(analysis, target_fc_pct=30.0, currency="USD"):
    """
    Send engine.py output to Gemini and return a merged dictionary ready
    for /review/<rev_id> and /updated-menu/<rev_id>.
    """
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY environment variable is not set. "
            "Export it in your terminal before running optimization."
        )

    if not analysis.get("categories"):
        raise ValueError("No menu items available to optimize.")

    # Trim payload to only what Gemini needs
    payload = {
        "currency": currency,
        "target_food_cost_pct": target_fc_pct,
        "summary": analysis["summary"],
        "categories": analysis["categories"],
    }

    prompt = (
        f"Optimize this restaurant menu for a target food cost of {target_fc_pct}% "
        f"(currency: {currency}).\n\n"
        f"Menu Engineering Data:\n{json.dumps(payload, indent=2)}"
    )

    model_name = os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen")
    client = genai.Client(api_key=api_key)

    response = None
    last_error = None
    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_schema=MenuOptimizationPlan,
                    temperature=0.3,
                ),
            )
            break
        except Exception as e:
            last_error = e
            if ("503" in str(e) or "429" in str(e)) and attempt < 2:
                time.sleep(2 * (attempt + 1))
                continue
            raise

    if response is None:
        raise last_error
    plan = response.parsed
    if plan is None:
        # Fallback in case SDK didn't auto-populate .parsed
        plan = MenuOptimizationPlan.model_validate_json(response.text)

    return _merge_with_engine(analysis, plan.model_dump())


def _merge_with_engine(analysis, ai_plan):
    """
    Combine AI recommendations with engine.py ground-truth metrics and
    recalculate projected food cost %, margin, and revenue in Python.
    """
    # Map AI recommendations by item_id
    rec_by_id = {rec["item_id"]: rec for rec in ai_plan["recommendations"]}

    updated_categories = {}
    projected_total_rev = 0.0
    projected_total_cost = 0.0

    for category, cat_data in analysis["categories"].items():
        merged_items = []

        for idx, item in enumerate(cat_data["items"], start=1):
            rec = rec_by_id.get(item["id"])

            if rec:
                new_price = round(float(rec["recommended_price"]), 2)
                placement = rec["placement"]
                display_order = int(rec["display_order"])
                action_tag = rec["action_tag"]
                rationale = rec["rationale"]
                updated_desc = rec["updated_description"]
            else:
                # Safe fallback if an item was omitted
                new_price = item["current_price"]
                placement = "Standard"
                display_order = idx
                action_tag = "Keep & Promote"
                rationale = "Retained current price and placement."
                updated_desc = item["description"]

            food_cost = item["food_cost"]
            units = item["units_sold"]
            old_price = item["current_price"]

            # Deterministic projections (assuming baseline sales volume)
            new_cm = round(new_price - food_cost, 2)
            new_fc_pct = round((food_cost / new_price * 100.0), 1) if new_price > 0 else 0.0
            price_diff = round(new_price - old_price, 2)
            price_diff_pct = (
                round((price_diff / old_price * 100.0), 1) if old_price > 0 else 0.0
            )

            include_in_menu = placement != "Consider Removing"
            if include_in_menu:
                projected_total_rev += new_price * units
                projected_total_cost += food_cost * units

            merged_items.append({
                "id": item["id"],
                "name": item["name"],
                "category": category,
                "quadrant": item["quadrant"],
                "units_sold": units,
                "food_cost": food_cost,
                "current_price": old_price,
                "current_fc_pct": item["food_cost_pct"],
                "current_cm": item["contribution_margin"],
                "recommended_price": new_price,
                "projected_fc_pct": new_fc_pct,
                "projected_cm": new_cm,
                "price_diff": price_diff,
                "price_diff_pct": price_diff_pct,
                "placement": placement,
                "display_order": display_order,
                "action_tag": action_tag,
                "rationale": rationale,
                "original_description": item["description"],
                "updated_description": updated_desc,
                "approved": include_in_menu,  # Manager can toggle on /review
            })

        # Sort category items by Gemini's strategic display_order
        merged_items.sort(key=lambda x: (x["display_order"], x["name"]))
        updated_categories[category] = merged_items

    projected_fc_pct = (
        round((projected_total_cost / projected_total_rev * 100.0), 1)
        if projected_total_rev > 0
        else 0.0
    )

    return {
        "executive_summary": ai_plan["executive_summary"],
        "category_notes": ai_plan["category_notes"],
        "projected_summary": {
            "current_revenue": analysis["summary"]["total_revenue"],
            "projected_revenue": round(projected_total_rev, 2),
            "current_fc_pct": analysis["summary"]["overall_fc_pct"],
            "projected_fc_pct": projected_fc_pct,
            "current_gross_profit": analysis["summary"]["gross_profit"],
            "projected_gross_profit": round(projected_total_rev - projected_total_cost, 2),
        },
        "categories": updated_categories,
    }


if __name__ == "__main__":
    # Quick standalone test in Codespaces terminal: python ai_advisor.py
    from engine import calculate_menu_engineering

    sample_items = [
        {"id": 1, "name": "Classic Beef Burger", "category": "Mains", "current_price": 12.00, "description": "Grilled beef patty with cheddar on brioche", "food_cost": 4.89, "ingredient_count": 4, "units_sold": 420},
        {"id": 2, "name": "Truffle Wagyu Burger", "category": "Mains", "current_price": 18.00, "description": "Double patty with truffle glaze and aged cheddar", "food_cost": 7.35, "ingredient_count": 4, "units_sold": 95},
        {"id": 3, "name": "Grilled Chicken Bowl", "category": "Mains", "current_price": 10.50, "description": "Marinated chicken breast over seasoned fries", "food_cost": 3.40, "ingredient_count": 2, "units_sold": 380},
        {"id": 4, "name": "Spicy Chicken Burger", "category": "Mains", "current_price": 11.00, "description": "Crispy chicken breast with house sauce", "food_cost": 2.91, "ingredient_count": 3, "units_sold": 85},
    ]

    analysis = calculate_menu_engineering(sample_items)
    result = generate_menu_recommendations(analysis, target_fc_pct=30.0, currency="USD")
    print(json.dumps(result, indent=2))
