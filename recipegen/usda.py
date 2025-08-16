from __future__ import annotations
import requests
def search_per100g(query: str, api_key: str | None):
    if not api_key: return None
    url = "https://api.nal.usda.gov/fdc/v1/foods/search"
    params = {"api_key": api_key, "query": query, "pageSize": 1}
    try:
        r = requests.get(url, params=params, timeout=10)
        r.raise_for_status()
        j = r.json()
        foods = j.get("foods") or []
        if not foods: return None
        nutrients = {n.get("nutrientName","").lower(): n.get("value") for n in foods[0].get("foodNutrients", [])}
        per100 = {
            "calories": nutrients.get("energy"),
            "fat_g": nutrients.get("total lipid (fat)"),
            "carbs_g": nutrients.get("carbohydrate, by difference"),
            "fiber_g": nutrients.get("fiber, total dietary"),
            "protein_g": nutrients.get("protein"),
        }
        return {k:v for k,v in per100.items() if v is not None}
    except Exception:
        return None
