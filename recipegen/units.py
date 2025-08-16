from __future__ import annotations
import re, yaml, pathlib
from typing import Optional, Dict, Any
from .builtins import BUILTIN_DENSITIES, SIZE_WEIGHTS

DATA = pathlib.Path(__file__).resolve().parent.parent / 'data'
CLEAN_RX = re.compile(r'\b(chopped|minced|diced|sliced|fresh|raw|peeled|ground)\b', re.I)

def load_yaml(p: pathlib.Path) -> Dict[str, Any]:
    try:
        if p.exists():
            with open(p, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f) or {}
    except Exception:
        pass
    return {}

def _clean_name(s: str) -> str:
    s = s.lower()
    s = re.sub(r'\(.*?\)', '', s)
    s = s.split(',')[0]
    s = CLEAN_RX.sub('', s)
    return re.sub(r'\s+', ' ', s).strip()

def _merged_densities() -> Dict[str, Dict[str, float]]:
    try:
        from .builtins import BUILTIN_DENSITIES as _B
    except Exception:
        _B = {}
    dens_over = load_yaml(DATA / 'density_overrides.yml')
    commons = load_yaml(DATA / 'common_densities.yml')
    merged: Dict[str, Dict[str, float]] = {}
    merged.update(_B or {})
    merged.update(commons or {})
    merged.update(dens_over or {})
    return merged

def normalize_volume_to_grams(name: str, amount: float, unit: Optional[str]) -> Optional[float]:
    if amount is None or unit is None: return None
    unit = unit.lower().strip()
    base = _clean_name(name)
    if unit in ('g', 'gram', 'grams'):
        try: return float(amount)
        except Exception: return None
    if unit in ('small','medium','large','clove','each','whole'):
        weights = None
        for key, table in SIZE_WEIGHTS.items():
            if key in base: weights = table; break
        if weights:
            if unit in weights: return float(amount) * float(weights[unit])
            if unit in ('each','whole') and 'medium' in weights: return float(amount) * float(weights['medium'])
    merged = _merged_densities()
    dens = merged.get(base) or (merged.get(base[:-1]) if base.endswith('s') else None)
    if dens:
        if unit in ('tsp','teaspoon','teaspoons'):
            v = dens.get('tsp_g'); 
            if isinstance(v,(int,float)): return float(amount)*float(v)
        if unit in ('tbsp','tablespoon','tablespoons'):
            v = dens.get('tbsp_g'); 
            if isinstance(v,(int,float)): return float(amount)*float(v)
        if unit in ('cup','cups','c'):
            v = dens.get('cup_g'); 
            if isinstance(v,(int,float)): return float(amount)*float(v)
        if unit in ('ml','milliliter','milliliters'):
            v = dens.get('ml_g') or dens.get('g_per_ml')
            if isinstance(v,(int,float)): return float(amount)*float(v)
    if unit in ('ml','milliliter','milliliters') and any(k in base for k in ('water','vinegar','juice')):
        return float(amount)
    return None
