from __future__ import annotations
import pathlib, yaml
from .builtins import BUILTIN_OVERRIDES
DATA = pathlib.Path(__file__).resolve().parent.parent / 'data'
def load_overrides():
    p = DATA / "ingredient_overrides.yml"
    if p.exists():
        try:
            with open(p, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        except Exception:
            return {}
    return {}
def override_per100(name: str):
    name = (name or "").strip().lower()
    o = load_overrides()
    if name in o and "per_100g" in o[name]:
        return o[name]["per_100g"]
    b = BUILTIN_OVERRIDES.get(name)
    if b: return b.get("per_100g")
    return None
