import json
import os
from datetime import date, datetime


class Meal:
    def __init__(self, meal_type, items, timing, is_special=False):
        self.meal_type = meal_type.strip().capitalize()
        self.items = [item.strip() for item in items if item.strip()]
        self.timing = timing.strip()
        self.is_special = is_special

    def get_formatted_items(self):
        return ", ".join(self.items) if self.items else "Not updated yet"

    def to_dict(self):
        return {
            "meal_type": self.meal_type,
            "items": self.items,
            "timing": self.timing,
            "is_special": self.is_special,
            "kind": "meal",
        }

    @classmethod
    def from_dict(cls, data):
        if data.get("kind") == "special" or data.get("is_special"):
            return SpecialMeal(
                meal_type=data["meal_type"],
                items=data.get("items", []),
                timing=data.get("timing", ""),
                note=data.get("note", "Special"),
            )
        return cls(
            meal_type=data["meal_type"],
            items=data.get("items", []),
            timing=data.get("timing", ""),
            is_special=False,
        )


class SpecialMeal(Meal):
    def __init__(self, meal_type, items, timing, note="Festival Special"):
        super().__init__(meal_type, items, timing, is_special=True)
        self.note = note.strip() or "Festival Special"

    def to_dict(self):
        base = super().to_dict()
        base["kind"] = "special"
        base["note"] = self.note
        return base


class DailyMenu:
    MEAL_ORDER = ["Breakfast", "Lunch", "Snacks", "Dinner"]

    def __init__(self, menu_date, note=""):
        self.menu_date = menu_date  # "YYYY-MM-DD"
        self.note = note.strip()
        self._meals = {}

    def upsert_meal(self, meal):
        self._meals[meal.meal_type.lower()] = meal

    def remove_meal(self, meal_type):
        return self._meals.pop(meal_type.strip().lower(), None) is not None

    def get_meals(self):
        ordered = []
        for m in self.MEAL_ORDER:
            if m.lower() in self._meals:
                ordered.append(self._meals[m.lower()])
        known = {m.lower() for m in self.MEAL_ORDER}
        for key, meal in self._meals.items():
            if key not in known:
                ordered.append(meal)
        return ordered

    def to_dict(self):
        return {
            "menu_date": self.menu_date,
            "note": self.note,
            "meals": [m.to_dict() for m in self.get_meals()],
        }

    @classmethod
    def from_dict(cls, data):
        dm = cls(data["menu_date"], data.get("note", ""))
        for m in data.get("meals", []):
            dm.upsert_meal(Meal.from_dict(m))
        return dm


class DailyMessManager:
    """Stores every day's menu independently by YYYY-MM-DD date (no weekly cycles)."""

    def __init__(self, storage_path="daily_menus.json"):
        self._storage_path = storage_path
        self._menus_by_date = {}
        self._load()

    @staticmethod
    def parse_date(date_str):
        if not date_str or not date_str.strip():
            return date.today(), True
        try:
            return datetime.strptime(date_str.strip(), "%Y-%m-%d").date(), True
        except ValueError:
            return date.today(), False

    def get_menu(self, target_date):
        return self._menus_by_date.get(target_date.isoformat())

    def save_meal(self, target_date, meal, day_note=""):
        key = target_date.isoformat()
        dm = self._menus_by_date.get(key)
        if not dm:
            dm = DailyMenu(key, note=day_note)
            self._menus_by_date[key] = dm
        elif day_note:
            dm.note = day_note.strip()
        dm.upsert_meal(meal)
        self._save()

    def delete_meal(self, target_date, meal_type):
        key = target_date.isoformat()
        dm = self._menus_by_date.get(key)
        if not dm:
            return False
        removed = dm.remove_meal(meal_type)
        if removed:
            if not dm.get_meals() and not dm.note:
                del self._menus_by_date[key]
            self._save()
        return removed

    def _save(self):
        payload = {k: dm.to_dict() for k, dm in sorted(self._menus_by_date.items())}
        with open(self._storage_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

    def _load(self):
        if not os.path.exists(self._storage_path):
            self._save()
            return
        with open(self._storage_path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        for key, dm_dict in payload.items():
            self._menus_by_date[key] = DailyMenu.from_dict(dm_dict)