import hmac
import os
from datetime import date, timedelta
from flask import Flask, flash, redirect, render_template, request, session, url_for
from models import DailyMessManager, Meal, SpecialMeal

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-daily-mess-key")
COOK_PASSCODE = os.environ.get("COOK_PASSCODE", "")

manager = DailyMessManager("daily_menus.json")
MEAL_TYPES = ["Breakfast", "Lunch", "Snacks", "Dinner"]


def is_cook_logged_in() -> bool:
    return bool(session.get("is_cook"))


@app.route("/cook/login", methods=["GET", "POST"])
def cook_login():
    next_date = (request.args.get("date") or request.form.get("date") or "").strip()

    if request.method == "POST":
        entered = request.form.get("passcode", "")
        if not COOK_PASSCODE:
            flash("Cook PIN is not configured on the server yet. Set COOK_PASSCODE in Render.", "error")
        elif hmac.compare_digest(entered, COOK_PASSCODE):
            session["is_cook"] = True
            flash("Cook mode unlocked.", "success")
            if next_date:
                return redirect(url_for("cook", date=next_date))
            return redirect(url_for("cook"))
        else:
            flash("Invalid cook PIN.", "error")

    return render_template("cook_login.html", date=next_date)


@app.route("/cook/logout")
def cook_logout():
    session.pop("is_cook", None)
    flash("Logged out of cook mode.", "info")
    return redirect(url_for("home"))


@app.route("/")
def home():
    raw_date = request.args.get("date")
    target_date, ok = manager.parse_date(raw_date)
    if not ok:
        flash(f"Invalid date '{raw_date}'. Showing today's menu.", "error")

    menu = manager.get_menu(target_date)
    return render_template(
        "index.html",
        target_date=target_date.isoformat(),
        day_name=target_date.strftime("%A"),
        prev_date=(target_date - timedelta(days=1)).isoformat(),
        next_date=(target_date + timedelta(days=1)).isoformat(),
        menu=menu,
        is_cook=is_cook_logged_in(),
    )


@app.route("/cook", methods=["GET", "POST"])
def cook():
    today_str = date.today().isoformat()
    requested_date = (request.args.get("date") or request.form.get("menu_date") or today_str).strip()

    if not is_cook_logged_in():
        return redirect(url_for("cook_login", date=requested_date))

    initial_date, _ = manager.parse_date(request.args.get("date") or today_str)

    form_data = {
        "menu_date": initial_date.isoformat(),
        "day_note": "",
        "meal_type": "Lunch",
        "timing": "",
        "items": "",
        "is_special": False,
        "note": "",
    }

    if request.method == "POST":
        action = request.form.get("action", "save")
        raw_date = request.form.get("menu_date", "")
        target_date, date_ok = manager.parse_date(raw_date)

        form_data.update(
            {
                "menu_date": raw_date.strip() or today_str,
                "day_note": request.form.get("day_note", "").strip(),
                "meal_type": request.form.get("meal_type", "Lunch").strip(),
                "timing": request.form.get("timing", "").strip(),
                "items": request.form.get("items", "").strip(),
                "is_special": request.form.get("is_special") == "on",
                "note": request.form.get("note", "").strip(),
            }
        )

        if not date_ok:
            flash("Please enter a valid date (YYYY-MM-DD).", "error")
            return render_template(
                "cook.html",
                meal_types=MEAL_TYPES,
                form_data=form_data,
                is_cook=True,
            )

        if action == "delete_meal":
            removed = manager.delete_meal(target_date, form_data["meal_type"])
            if removed:
                flash(f"Removed {form_data['meal_type']} for {target_date.isoformat()}.", "success")
            else:
                flash(f"No {form_data['meal_type']} found for {target_date.isoformat()}.", "info")
            return redirect(url_for("cook", date=target_date.isoformat()))

        errors = []
        if form_data["meal_type"] not in MEAL_TYPES:
            errors.append("Choose a valid meal type.")
        if not form_data["timing"]:
            errors.append("Timing is required.")
        cleaned_items = [x.strip() for x in form_data["items"].split(",") if x.strip()]
        if not cleaned_items:
            errors.append("Enter at least one food item.")

        if errors:
            for err in errors:
                flash(err, "error")
            return render_template(
                "cook.html",
                meal_types=MEAL_TYPES,
                form_data=form_data,
                is_cook=True,
            )

        meal = (
            SpecialMeal(form_data["meal_type"], cleaned_items, form_data["timing"], note=form_data["note"])
            if form_data["is_special"]
            else Meal(form_data["meal_type"], cleaned_items, form_data["timing"], is_special=False)
        )
        manager.save_meal(target_date, meal, day_note=form_data["day_note"])
        flash(f"Saved {form_data['meal_type']} for {target_date.isoformat()}.", "success")
        return redirect(url_for("cook", date=target_date.isoformat()))

    existing = manager.get_menu(initial_date)
    if existing and existing.note:
        form_data["day_note"] = existing.note

    return render_template(
        "cook.html",
        meal_types=MEAL_TYPES,
        form_data=form_data,
        is_cook=True,
    )


if __name__ == "__main__":
    app.run(debug=True)