from __future__ import annotations
import re, pathlib, pdfplumber
from typing import List, Dict, Any

ING_START = re.compile(r'^\s*(ingredients?)\s*$', re.I)
STEP_START = re.compile(r'^\s*(instructions?|method|directions)\s*$', re.I)
SERVINGS_RE = re.compile(r'servings?\s*[:\-]\s*([0-9]+)', re.I)

SUBHEADER_HINTS = [r'^\s*for\b', r'^\s*to\s+make\b', r':\s*$', r'\bfilling\b', r'\btopping\b', r'\bdough\b|\bcrust\b']

def looks_like_subheader(line: str) -> bool:
    s = line.strip()
    if not s or len(s) <= 2: return True
    if re.search(r':\s*$', s): return True
    if not re.search(r'[0-9]', s):
        for rx in SUBHEADER_HINTS:
            if re.search(rx, s, re.I): return True
        words = s.split()
        if len(words) <= 7 and all(w[:1].isupper() for w in words if w): return True
    return False

def read_pdf_text(pdf_path: pathlib.Path) -> str:
    chunks: List[str] = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        for page in pdf.pages:
            t = page.extract_text() or ""
            t = t.replace('\u2022', '-')  # normalize bullets
            chunks.append(t)
    return "\n".join(chunks)

FRACTION_MAP = {'¼':0.25,'½':0.5,'¾':0.75,'⅐':1/7,'⅑':1/9,'⅒':0.1,'⅓':1/3,'⅔':2/3,'⅕':0.2,'⅖':0.4,'⅗':0.6,'⅘':0.8,'⅙':1/6,'⅚':5/6,'⅛':0.125,'⅜':0.375,'⅝':0.625,'⅞':0.875}
UNIT_RX = r'(cups?|cup|c|tablespoons?|tbsp|teaspoons?|tsp|grams?|g|kg|milliliters?|ml)'

def _to_float_amount(txt: str):
    txt = txt.strip()
    m = re.match(r'^(\d+)\s+(\d+)/(\d+)$', txt)
    if m: w,n,d = m.groups(); return float(w) + float(n)/float(d)
    m = re.match(r'^(\d+)/(\d+)$', txt)
    if m: n,d = m.groups(); return float(n)/float(d)
    if len(txt)==1 and txt in FRACTION_MAP: return float(FRACTION_MAP[txt])
    try: return float(txt)
    except: return None

def tolerant_amount_size_name(line: str):
    m = re.match(r'^\s*[-•]?\s*([\d]+(?:\.[\d]+)?(?:\s+[\d]+/[\d]+)?|[\d]+/[\d]+|[¼½¾⅐⅑⅒⅓⅔⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞])\s*(small|medium|large|clove|each|whole)\s+(.+?)\s*$', line, re.I)
    if not m: return None
    amt_txt, size, name = m.group(1), m.group(2), m.group(3)
    amt = _to_float_amount(amt_txt)
    if amt is None: return None
    return {'name': name.strip(), 'amount': amt, 'unit': size.lower()}

def tolerant_amount_unit_name(line: str):
    m = re.match(r'^\s*[-•]?\s*([\d]+(?:\.[\d]+)?(?:\s+[\d]+/[\d]+)?|[\d]+/[\d]+|[¼½¾⅐⅑⅒⅓⅔⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞])\s*' + UNIT_RX + r'(?:\s+of)?\s+(.+?)\s*$', line, re.I)
    if not m: return None
    amt_txt, unit, name = m.group(1), m.group(2), m.group(3)
    amt = _to_float_amount(amt_txt)
    if amt is None: return None
    return {'name': name.strip(), 'amount': amt, 'unit': unit.lower()}

def parse_ingredient_line(line: str):
    t = tolerant_amount_size_name(line) or tolerant_amount_unit_name(line)
    if t: return t
    s = line.strip()
    if s and not looks_like_subheader(s):
        return {'name': s, 'amount': None, 'unit': None}
    return None

def parse_recipe_pdf(pdf_path: pathlib.Path):
    text = read_pdf_text(pdf_path)
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    servings = None
    ingredients, steps = [], []
    mode = None
    for line in lines:
        m = SERVINGS_RE.search(line)
        if m:
            try: servings = int(m.group(1))
            except: pass
        if ING_START.match(line): mode = 'ing'; continue
        if STEP_START.match(line): mode = 'step'; continue
        if mode == 'ing':
            parsed = parse_ingredient_line(line)
            if parsed: ingredients.append(parsed)
        elif mode == 'step':
            steps.append(line)
    if not ingredients:
        for line in lines:
            parsed = parse_ingredient_line(line)
            if parsed: ingredients.append(parsed)
    if not ingredients:
        raise ValueError(f"No ingredients detected in {pdf_path.name}. Ensure headings 'Ingredients'/'Instructions' exist.")
    return {'servings': servings or 1, 'ingredients': ingredients, 'instructions': steps or []}
