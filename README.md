# MenuEngine AI — Restaurant Menu Engineering & AI Pricing Optimizer
#### Video Demo: [https://youtu.be/l1qNU_3OTAM](https://youtu.be/l1qNU_3OTAM)
#### Live Deployment: [https://menu-engineering-ki9i.onrender.com](https://menu-engineering-ki9i.onrender.com)

## Description

**MenuEngine AI** is a full-stack web application built with Python, Flask, SQLite, Bootstrap, Chart.js, and the Google Gemini API (`google-genai`) as my CS50x final project. Designed for food and beverage (F&B) operators and restaurant managers, the application transforms raw ingredient costs, standardized recipes, menu prices, and point-of-sale (PoS) unit sales logs into actionable menu engineering decisions.

Traditional restaurant pricing often relies on intuition or blanket markups without accounting for both item-level contribution margin and sales mix popularity. MenuEngine AI automates the **Kasavana & Smith Menu Engineering Matrix**, classifying every menu item into one of four strategic quadrants—**Stars**, **Plowhorses**, **Puzzles**, or **Dogs**—and pairs deterministic financial analysis with structured AI recommendations for repricing, recipe/portion adjustments, menu placement, and merchandising copy.

---

## Core Features

1. **Multi-User Authentication & Account Preferences**
   * Secure user registration, login, and session management (`werkzeug.security` password hashing).
   * Per-user configuration for display currency (e.g., `USD`, `MYR`, `QAR`) and target food cost percentage (`target_fc_pct`).

2. **Four-Step Relational CSV Ingestion Pipeline**
   * Validates, normalizes, and upserts restaurant data in relational dependency order (`ingredients.csv` → `menu.csv` → `recipes.csv` → `sales.csv`).
   * Automatically strips UTF-8 BOM headers, validates numeric and date (`YYYY-MM-DD`) fields, enforces foreign-key integrity against user-owned ingredients and menu items, and surfaces row-level warnings without crashing on partial formatting issues.
   * Includes downloadable CSV templates and a one-click **Load Sample Restaurant Data** option for immediate testing.

3. **Deterministic Menu Engineering Engine (`engine.py`)**
   * Computes exact recipe food cost per dish from ingredient unit costs and recipe quantities.
   * Calculates food cost percentage, unit contribution margin, total revenue, total food cost, total gross profit, and sales mix share across optional date ranges (`start_date` to `end_date`).
   * Evaluates each dish against the menu's average contribution margin and the 70% popularity benchmark (`(100% / N) * 0.70`) to assign **Star**, **Plowhorse**, **Puzzle**, or **Dog** classifications.

4. **AI Menu Optimization & Human-in-the-Loop Review (`ai_advisor.py`)**
   * Sends the structured menu engineering analysis and target food cost threshold to Google Gemini using structured JSON schema validation (`pydantic`).
   * Generates recommended prices, visual menu placement (`Top Right Box`, `Featured Callout`, `Standard List`, `Remove / Reposition`), action tags, and refreshed menu descriptions.
   * Saves AI output as a `draft` revision in `menu_revisions`, allowing managers to edit recommended prices, adjust display ordering, toggle item approvals, inspect live recalculated revenue and food cost projections, publish the final menu, and export it as a UTF-8 BOM CSV file.

---

## Project Structure

```text
├── app.py                  # Main Flask application, routes, session handling, and CSV export
├── engine.py               # Kasavana & Smith menu engineering calculations & quadrant classification
├── ai_advisor.py           # Google Gemini API integration with Pydantic structured output
├── csv_helpers.py          # UTF-8 BOM CSV parsing, validation, foreign-key checks, and SQLite upserts
├── helpers.py              # Login decorator, currency formatter, and database query helpers
├── schema.sql              # SQLite relational schema (users, ingredients, menu_items, recipes, sales_logs, menu_revisions)
├── requirements.txt        # Python dependencies (Flask, cs50, google-genai, pydantic, python-dotenv, gunicorn)
├── templates/
│   ├── layout.html         # Base Bootstrap 5 navigation layout and flash alert renderer
│   ├── login.html          # User login page
│   ├── register.html       # Account creation with currency and target food cost setup
│   ├── import.html         # 4-step CSV upload interface, sample data loader, and template downloads
│   ├── dashboard.html      # KPI summary cards, Chart.js quadrant matrix, item breakdown table, and AI trigger
│   ├── review.html         # Interactive manager review editor for AI pricing and placement drafts
│   └── updated_menu.html   # Published menu view with category grouping and CSV export
└── uploads/
    └── sample_data/        # Sample ingredients.csv, menu.csv, recipes.csv, and sales.csv files

## Acknowledgments & AI Attribution

* **CS50x:** Built as my final project for Harvard's CS50x (2026).
* **AI Tools Disclosure:** In accordance with CS50x's Academic Honesty Policy, **Google Gemini** was used during development as a pair-programming and debugging assistant for architectural planning, Pydantic/Gemini API integration, CSV validation edge cases, Chart.js visualization setup, and `README.md` drafting. **ElevenLabs** was used to generate the voiceover narration from my written walkthrough script for the demo video.
