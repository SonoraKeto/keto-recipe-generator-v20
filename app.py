from __future__ import annotations
import io, zipfile, uuid, pathlib, os
from typing import Dict, Any, Optional, List
from fastapi import FastAPI, UploadFile, Form
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware

from recipegen.parsers import parse_recipe_pdf
from recipegen.units import normalize_volume_to_grams
from recipegen import nutrition as nutrition_mod
import recipegen.usda as usda

APP_VERSION = "v21"

app = FastAPI(title="Keto Recipe Site Builder", version=APP_VERSION)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_headers=["*"], allow_methods=["*"])

FORM_HTML = """
<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Keto Recipe Site Builder</title>
<style>
body{font-family:system-ui,-apple-system,Arial;max-width:720px;margin:2rem auto;padding:0 1rem}
label{display:block;margin:.5rem 0 .2rem}
input,button{font-size:1rem;padding:.5rem}
.card{border:1px solid #ddd;border-radius:8px;padding:1rem;margin-top:1rem}
</style>
</head><body>
<h1>🍳 Keto Recipe Site Builder</h1>
<p>Upload a ZIP that contains: <strong>recipe.pdf</strong> and one image (jpg/png/webp).</p>
<div class="card">
<form id="f" method="post" action="/build" enctype="multipart/form-data">
  <label>Assets ZIP (*.zip)</label>
  <input type="file" name="assets" required accept=".zip"><br>
  <label>Site base URL (your Netlify site)</label>
  <input type="text" name="site_base_url" value="https://example.netlify.app" required>
  <label>Slug (page path)</label>
  <input type="text" name="slug" value="my-recipe" required>
  <label>Title</label>
  <input type="text" name="title" value="My Keto Recipe" required>
  <label>Image alt text</label>
  <input type="text" name="image_alt" value="Recipe photo">
  <label>USDA API key (optional)</label>
  <input type="text" name="usda_key" placeholder="Leave blank to skip live lookup">
  <p><button type="submit">Build Netlify ZIP</button></p>
</form>
</div>
<div class="card">
  <h3>Quick self-test (no PDF needed)</h3>
  <p><a href="/selftest">Run /selftest</a> — downloads a demo site ZIP so you can confirm downloads work.</p>
</div>
<p style="opacity:.7">Build: {ver}</p>
</body></html>
""".format(ver=APP_VERSION)

@app.get("/", response_class=HTMLResponse)
def index():
    return FORM_HTML

@app.get("/health")
def health():
    return {"ok": True, "version": APP_VERSION}

@app.get("/diagnostics", response_class=JSONResponse)
def diagnostics():
    writable_tmp = os.access("/tmp", os.W_OK)
    return {"version": APP_VERSION, "cwd": os.getcwd(), "tmp_writable": writable_tmp, "env_PORT": os.getenv("PORT")}

def build_html(title: str, site_base_url: str, slug: str, macros: Dict[str, float], ingredients: List[Dict[str, Any]], steps: List[str], image_tag: str) -> str:
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="canonical" href="{site_base_url.rstrip('/')}/{slug}/">
<meta name="description" content="{title} keto recipe">
<style>body{{font-family:system-ui,-apple-system,Arial;max-width:720px;margin:2rem auto;padding:0 1rem}} .macros span{{display:inline-block;min-width:9ch}}</style>
</head><body>
<h1>{title}</h1>
{image_tag}
<section class="macros">
  <h2>Macros (full recipe)</h2>
  <p><span>Calories:</span> {macros['calories']}</p>
  <p><span>Fat (g):</span> {macros['fat_g']}</p>
  <p><span>Carbs (g):</span> {macros['carbs_g']}</p>
  <p><span>Fiber (g):</span> {macros['fiber_g']}</p>
  <p><span>Net Carbs (g):</span> {macros['net_carbs_g']}</p>
  <p><span>Protein (g):</span> {macros['protein_g']}</p>
</section>
<h2>Ingredients</h2>
<ul>
{''.join(f"<li>{(i['amount'] or '')} {(i['unit'] or '')} {i['name']}</li>" for i in ingredients)}
</ul>
<h2>Instructions</h2>
<ol>
{''.join(f"<li>{s}</li>" for s in steps)}
</ol>
</body></html>"""

def summarize(results: List[Dict[str, Any]]) -> Dict[str, float]:
    def val(d, k): return (d or {}).get(k) or 0.0
    totals = {"calories":0.0,"fat_g":0.0,"carbs_g":0.0,"fiber_g":0.0,"protein_g":0.0}
    for r in results:
        if r.get("grams") and r.get("per100"):
            ratio = float(r["grams"]) / 100.0
            totals["calories"] += ratio * val(r["per100"], "calories")
            totals["fat_g"]    += ratio * val(r["per100"], "fat_g")
            totals["carbs_g"]  += ratio * val(r["per100"], "carbs_g")
            totals["fiber_g"]  += ratio * val(r["per100"], "fiber_g")
            totals["protein_g"]+= ratio * val(r["per100"], "protein_g")
    totals = {k: round(v, 1) for k, v in totals.items()}
    totals["net_carbs_g"] = round(max(totals["carbs_g"] - totals["fiber_g"], 0.0), 1)
    return totals

@app.get("/selftest")
def selftest(site_base_url: str = "https://example.netlify.app", slug: str = "demo-selftest", title: str = "Demo Keto Recipe"):
    ingredients = [
        {"name":"olive oil", "amount":2, "unit":"tbsp"},
        {"name":"onion", "amount":1, "unit":"medium"},
        {"name":"lime juice", "amount":2, "unit":"tbsp"},
        {"name":"salt", "amount":0.5, "unit":"tsp"},
    ]
    results = []
    for ing in ingredients:
        grams = normalize_volume_to_grams(ing["name"], ing["amount"], ing["unit"])
        per100 = nutrition_mod.override_per100(ing["name"])
        results.append({**ing, "grams": grams, "per100": per100})
    macros = summarize(results)

    out = pathlib.Path(f"/tmp/selftest-{uuid.uuid4().hex}")
    (out / "assets").mkdir(parents=True, exist_ok=True)
    html = build_html(title, site_base_url, slug, macros, ingredients, ["Mix and enjoy."], image_tag="")
    (out / "index.html").write_text(html, encoding="utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in out.rglob("*"):
            zf.write(p, p.relative_to(out).as_posix())
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/zip", headers={"Content-Disposition": f"attachment; filename={slug}.zip"})

@app.post("/build")
async def build(
    assets: UploadFile,
    site_base_url: str = Form("https://example.netlify.app"),
    slug: str = Form("my-recipe"),
    title: str = Form("My Keto Recipe"),
    image_alt: str = Form("Recipe photo"),
    usda_key: Optional[str] = Form(None)
):
    tmp = pathlib.Path(f"/tmp/build-{uuid.uuid4().hex}")
    tmp.mkdir(parents=True, exist_ok=True)
    raw = tmp / "raw.zip"
    raw.write_bytes(await assets.read())
    try:
        import zipfile as _zf
        with _zf.ZipFile(raw, "r") as zf:
            zf.extractall(tmp)
    except Exception as e:
        return JSONResponse({"error": f"Could not read zip: {e}"}, status_code=400)

    recipe_pdf = next(iter(list(tmp.glob("**/*recipe*.pdf")) or list(tmp.glob("**/*.pdf"))), None)
    if not recipe_pdf:
        return JSONResponse({"error": "No recipe PDF found in upload."}, status_code=400)
    try:
        data = parse_recipe_pdf(recipe_pdf)
    except Exception as e:
        return JSONResponse({"error": f"PDF parse failed: {e}"}, status_code=400)

    results: List[Dict[str, Any]] = []
    for ing in data["ingredients"]:
        name = ing["name"]
        amt, unit = ing["amount"], ing["unit"]
        grams = normalize_volume_to_grams(name, amt, unit) if (amt is not None and unit) else None
        per100 = nutrition_mod.override_per100(name) or (usda.search_per100g(name, api_key=usda_key) if usda_key else None)
        results.append({"name": name, "amount": amt, "unit": unit, "grams": grams, "per100": per100})
    macros = summarize(results)

    out = tmp / "site"
    (out / "assets").mkdir(parents=True, exist_ok=True)

    img = None
    for ext in ("*.jpg","*.jpeg","*.png","*.webp"):
        found = list(tmp.glob(f"**/{ext}"))
        if found:
            img = found[0]; break
    img_tag = ""
    if img:
        target = out / "assets" / f"{slug}{img.suffix.lower()}"
        target.write_bytes(img.read_bytes())
        img_tag = f"<img src='assets/{slug}{img.suffix.lower()}' alt='{image_alt}' style='max-width:100%;height:auto'/>"

    html = build_html(title, site_base_url, slug, macros, data["ingredients"], data["instructions"], img_tag)
    (out / "index.html").write_text(html, encoding="utf-8")

    zip_bytes = io.BytesIO()
    with zipfile.ZipFile(zip_bytes, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in out.rglob("*"):
            zf.write(p, p.relative_to(out).as_posix())
    zip_bytes.seek(0)
    return StreamingResponse(zip_bytes, media_type="application/zip", headers={"Content-Disposition": f"attachment; filename={slug}.zip"})
