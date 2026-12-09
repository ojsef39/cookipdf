#!/usr/bin/env python3
"""Render Cookidoo recipes as printable A4 PDFs."""

import argparse
import os
import re
import sys
from html import escape
from pathlib import Path

from playwright.sync_api import sync_playwright

PROFILE_DIR = (
    Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    / "cookipdf/profile"
)
AUTH_COOKIE = "v-authenticated"
REPO = "https://github.com/ojsef39/cookipdf"

EXTRACT_JS = r"""
() => {
  const q = (s, r = document) => r.querySelector(s);
  const qa = (s, r = document) => [...r.querySelectorAll(s)];
  const text = el => (el ? el.textContent.replace(/\s+/g, ' ').trim() : '');
  const esc = s => s.replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const rich = el => [...el.childNodes].map(n => {
    if (n.nodeType === 3) return esc(n.textContent);
    if (n.nodeType !== 1) return '';
    if (['NOBR', 'B', 'STRONG'].includes(n.nodeName)) return '<b>' + esc(n.textContent) + '</b>';
    return rich(n);
  }).join('').replace(/\s+/g, ' ').trim();
  const heading = sec => text(q(':scope > h5, :scope > h6, :scope > p', sec));
  const largest = img => {
    if (!img) return '';
    const set = (img.getAttribute('srcset') || '').split(',').map(s => s.trim().split(' ')[0]).filter(Boolean);
    return set.length ? set[set.length - 1] : img.src;
  };

  const ingredientGroups = qa('#ingredients-section .recipe-content__inner-section').map(sec => ({
    title: heading(sec),
    items: qa('recipe-ingredient', sec).map(el => ({
      name: text(q('.recipe-ingredient__name', el)),
      description: text(q('.recipe-ingredient__description', el)),
      amount: text(q('.recipe-ingredient__amount', el)),
      alternative: text(q('.recipe-ingredient__alternative', el)),
      icon: largest(q('.recipe-ingredient__image', el)),
    })),
  }));

  const stepGroups = qa('#preparation-steps-section .recipe-content__inner-section').map(sec => ({
    title: heading(sec),
    steps: qa('ol > li', sec).map(rich),
  }));

  return {
    authenticated: document.documentElement.classList.contains('is-authenticated'),
    title: text(q('h1.recipe-card__name')),
    image: largest(q('img.recipe-card__image')),
    badges: qa('rdp-badges button').map(text),
    rating: text(q('.recipe-card__content .core-rating__counter')),
    ratingLabel: text(q('.recipe-card__content .core-rating__label')),
    params: qa('.recipe-card__cook-param').map(el => ({
      icon: ((q('.icon', el) || {}).className || '').replace(/.*icon--/, ''),
      text: text(q('span:last-child', el)),
    })),
    ingredientGroups,
    stepGroups,
    tips: qa('#tips-section > ul > li').map(rich),
  };
}
"""

ICONS = {
    "time-preparation": '<path d="M4 20h16M6 16l9-9 3 3-9 9H6z"/>',
    "time": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "servings": '<path d="M3 12h18a9 9 0 0 1-18 0zM12 4v3M8 5l1 2M16 5l-1 2"/>',
}

CSS = """
@page { size: A4; margin: 14mm 14mm 16mm; }
* { box-sizing: border-box; }
body { margin: 0; font: 10pt/1.45 "Helvetica Neue", Helvetica, Arial, sans-serif; color: #2b2b2b; }
.top { display: grid; grid-template-columns: 1fr 1fr; gap: 8mm; align-items: center; margin-bottom: 7mm; }
.photo { width: 100%; aspect-ratio: 584 / 480; object-fit: cover; border-radius: 10px; display: block; }
.badges { display: flex; gap: 6px; margin-bottom: 4mm; }
.badge { background: #f0f0ee; border-radius: 4px; padding: 2px 8px; font-size: 7.5pt; font-weight: 600; letter-spacing: .04em; }
h1 { font-size: 21pt; line-height: 1.2; font-weight: 500; margin: 0 0 3mm; }
.rating { color: #555; font-size: 9pt; margin-bottom: 4mm; }
.stars { color: #2b2b2b; letter-spacing: 1px; font-size: 11pt; }
.stars .off { color: #d6d6d6; }
.rating b { margin: 0 4px 0 6px; }
.param { display: flex; align-items: center; gap: 8px; color: #444; margin: 2.2mm 0; }
.param svg { width: 15px; height: 15px; fill: none; stroke: #444; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
.main { display: grid; grid-template-columns: 37% 1fr; gap: 6mm; align-items: start; }
.card { border: 1px solid #e6e6e3; border-radius: 10px; padding: 4.5mm 5mm; margin-bottom: 5mm; }
h2 { font-size: 12pt; font-weight: 600; margin: 0 0 3mm; }
h3 { font-size: 10pt; font-weight: 600; margin: 4mm 0 2mm; color: #555; }
.ingredients { list-style: none; margin: 0; padding: 0; }
.ingredients li { display: grid; grid-template-columns: 24px 1fr auto; gap: 8px; align-items: center; padding: 1.8mm 0; break-inside: avoid; }
.ingredients img { width: 24px; height: 24px; object-fit: contain; }
.ingredients .amount { text-align: right; white-space: nowrap; color: #444; }
.ingredients small { display: block; color: #888; font-size: 8pt; line-height: 1.3; }
.steps { margin: 0; padding-left: 0; list-style: none; counter-reset: step; }
.steps li { counter-increment: step; display: grid; grid-template-columns: 7mm 1fr; margin-bottom: 3mm; break-inside: avoid; }
.steps li::before { content: counter(step); color: #555; }
.steps b { font-weight: 700; }
.tips { margin: 0; padding-left: 4.5mm; }
.tips li { margin-bottom: 2mm; break-inside: avoid; }
.source { color: #aaa; font-size: 7pt; margin-top: 2mm; word-break: break-all; }
.source a { color: inherit; }
"""


def stars(rating: str) -> str:
    try:
        full = round(float(rating))
    except ValueError:
        return ""
    return (
        '<span class="stars">'
        + "★" * full
        + f'<span class="off">{"★" * (5 - full)}</span></span>'
    )


def render(r: dict, source: str) -> str:
    e = escape
    badges = "".join(f'<span class="badge">{e(b)}</span>' for b in r["badges"])
    params = "".join(
        f'<div class="param"><svg viewBox="0 0 24 24">{ICONS.get(p["icon"], ICONS["time"])}</svg>{e(p["text"])}</div>'
        for p in r["params"]
    )
    rating = (
        f'<div class="rating">{stars(r["rating"])}<b>{e(r["rating"])}</b>{e(r["ratingLabel"])}</div>'
        if r["rating"]
        else ""
    )

    ingredients = ""
    for g in r["ingredientGroups"]:
        if g["title"]:
            ingredients += f"<h3>{e(g['title'])}</h3>"
        ingredients += '<ul class="ingredients">'
        for i in g["items"]:
            icon = f'<img src="{e(i["icon"])}">' if i["icon"] else "<span></span>"
            notes = "".join(
                f"<small>{e(t)}</small>"
                for t in (i["description"], i["alternative"] and f"oder {i['alternative']}")
                if t
            )
            ingredients += f'<li>{icon}<div>{e(i["name"])}{notes}</div><span class="amount">{e(i["amount"])}</span></li>'
        ingredients += "</ul>"

    steps = ""
    for g in r["stepGroups"]:
        if g["title"]:
            steps += f"<h3>{e(g['title'])}</h3>"
        steps += '<ol class="steps">' + "".join(f"<li><span>{s}</span></li>" for s in g["steps"]) + "</ol>"

    tips = (
        '<div class="card"><h2>Tipps</h2><ul class="tips">'
        + "".join(f"<li>{t}</li>" for t in r["tips"])
        + "</ul></div>"
        if r["tips"]
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><title>{e(r["title"])}</title><style>{CSS}</style></head>
<body>
  <section class="top">
    <img class="photo" src="{e(r["image"])}">
    <div>
      <div class="badges">{badges}</div>
      <h1>{e(r["title"])}</h1>
      {rating}
      {params}
    </div>
  </section>
  <section class="main">
    <div class="card"><h2>Zutaten</h2>{ingredients}</div>
    <div>
      <div class="card"><h2>Zubereitung</h2>{steps}</div>
      {tips}
      <div class="source">{e(source)}<br>Erstellt mit <a href="{REPO}">cookipdf</a> · {REPO.removeprefix("https://")}</div>
    </div>
  </section>
</body></html>"""


def filename(title: str) -> str:
    return re.sub(r"[^\w]+", "-", title).strip("-") or "rezept"


def logged_in(ctx) -> bool:
    return any(c["name"] == AUTH_COOKIE for c in ctx.cookies())


def login(p, url: str) -> None:
    ctx = p.chromium.launch_persistent_context(PROFILE_DIR, headless=False)
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto(url)
    print("Log in to Cookidoo in the browser window; it closes by itself afterwards.")
    while not logged_in(ctx):
        page.wait_for_timeout(1000)
    ctx.close()


def main() -> int:
    ap = argparse.ArgumentParser(prog="cookipdf", description=__doc__)
    ap.add_argument("sources", nargs="+", help="Cookidoo recipe URLs or saved recipe .html files")
    ap.add_argument("-o", "--out-dir", type=Path, default=Path("Rezepte"))
    ap.add_argument("--login", action="store_true", help="log in again even if a session exists")
    ap.add_argument("--keep-html", action="store_true", help="also write the generated HTML next to the PDF")
    args = ap.parse_args()

    urls = [s for s in args.sources if not Path(s).is_file()]
    args.out_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PROFILE_DIR, headless=True)
        if urls and (args.login or not logged_in(ctx)):
            ctx.close()
            login(p, urls[0])
            ctx = p.chromium.launch_persistent_context(PROFILE_DIR, headless=True)

        failed = 0
        for src in args.sources:
            page = ctx.new_page()
            path = Path(src)
            if path.is_file():
                page.route("**/*", lambda route: route.continue_() if route.request.url.startswith("file:") else route.abort())
                page.goto(path.resolve().as_uri())
            else:
                page.goto(src, wait_until="domcontentloaded")
            recipe = page.evaluate(EXTRACT_JS)
            page.close()

            if not recipe["title"] or not any(g["items"] for g in recipe["ingredientGroups"]):
                hint = "" if recipe["authenticated"] else " (not logged in, try --login)"
                print(f"error: no recipe found at {src}{hint}", file=sys.stderr)
                failed += 1
                continue

            doc = render(recipe, src)
            out = args.out_dir / f"{filename(recipe['title'])}.pdf"
            if args.keep_html:
                out.with_suffix(".html").write_text(doc, encoding="utf-8")
            page = ctx.new_page()
            page.set_content(doc, wait_until="networkidle")
            page.pdf(path=out, print_background=True, prefer_css_page_size=True)
            page.close()
            print(out)

        ctx.close()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
