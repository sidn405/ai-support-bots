#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, re, sys
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, NavigableString, Tag

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome Safari"

def fetch_html(url: str, timeout: float = 20.0) -> str:
    r = requests.get(url, headers={"User-Agent": UA}, timeout=timeout)
    r.raise_for_status()
    return r.text

def absolutize_links(root: Tag, base: str) -> None:
    for a in root.find_all("a"):
        href = a.get("href")
        text = a.get_text(strip=True)
        if href:
            a.string = f"{text} ({urljoin(base, href)})" if text else urljoin(base, href)

def normalize_ws(s: str) -> str:
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()

def textify(el: Tag) -> str:
    # Prefer newline separation for block elements
    for br in el.find_all(["br"]):
        br.replace_with("\n")
    for block in el.find_all(["p","li","ul","ol","h1","h2","h3","h4","h5","h6"]):
        if block and block.text and (block.next_sibling and not isinstance(block.next_sibling, NavigableString)):
            block.append("\n")
    txt = el.get_text("\n", strip=True)
    return normalize_ws(txt)

# ---- Extractors -------------------------------------------------------------

def extract_elementor_accordion(soup: BeautifulSoup, base: str) -> list[dict]:
    out: list[dict] = []
    accs = soup.select(".elementor-accordion, .elementor-widget-accordion")
    for acc in accs:
        items = acc.select(".elementor-accordion-item")
        for it in items:
            q_el = it.select_one(".elementor-tab-title")
            a_el = it.select_one(".elementor-tab-content")
            if not q_el or not a_el:
                continue
            # Convert inline links to "text (url)" so info survives plain-text export
            absolutize_links(a_el, base)
            q = normalize_ws(q_el.get_text(" ", strip=True))
            a = textify(a_el)
            if q and a:
                out.append({"q": q, "a": a})
    return out

def extract_heading_blocks(soup: BeautifulSoup, base: str) -> list[dict]:
    # Pattern: <h2/h3>Question</h2> ...paragraphs/lists... until next heading of same/larger rank
    out: list[dict] = []
    content = soup.select_one("main, article, .entry-content, .elementor-widget-container, .post-content, .container")
    root = content or soup.body or soup
    headings = root.find_all(["h2","h3"])
    for h in headings:
        q = normalize_ws(h.get_text(" ", strip=True))
        # gather siblings until next heading (same or higher level)
        answer_frag = []
        for sib in h.next_siblings:
            if isinstance(sib, NavigableString):
                continue
            if isinstance(sib, Tag) and sib.name in ["h2","h3"]:
                break
            if isinstance(sib, Tag):
                answer_frag.append(sib)
        if not answer_frag: 
            continue
        holder = soup.new_tag("div")
        for s in answer_frag:
            holder.append(s.clone() if hasattr(s, "clone") else s)
        absolutize_links(holder, base)
        a = textify(holder)
        # Heuristics: ignore tiny "answers"
        if q and a and len(a) >= 30:
            out.append({"q": q, "a": a})
    return out

def extract_details_summary(soup: BeautifulSoup, base: str) -> list[dict]:
    out: list[dict] = []
    for det in soup.find_all("details"):
        sum_el = det.find("summary")
        if not sum_el: 
            continue
        body = det
        absolutize_links(body, base)
        q = normalize_ws(sum_el.get_text(" ", strip=True))
        a = textify(body)
        if q and a:
            out.append({"q": q, "a": a})
    return out

def dedupe_faqs(faqs: list[dict]) -> list[dict]:
    seen = set()
    out = []
    for it in faqs:
        key = re.sub(r"\W+", " ", it["q"]).strip().lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out

# ---- Brand JSON IO ----------------------------------------------------------

def load_brand(path: Path) -> dict:
    if not path.exists():
        return {"name": path.stem, "bot_name": "Support Bot", "welcome": "Hi!", "links": {}, "faqs": [], "patterns": []}
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)

def save_brand(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ---- Main -------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Import Q&A from a FAQ URL into a Tier-1 brand JSON.")
    ap.add_argument("--url", required=True, help="FAQ page URL (e.g., https://help.servmask.com/faq/frequently-asked-questions/)")
    ap.add_argument("--company-id", required=True, help="Brand/company id (e.g., servmask)")
    ap.add_argument("--brand-file", default=None, help="Path to brand JSON (default: services/tier1_faq/brands/<company_id>.json)")
    ap.add_argument("--replace", action="store_true", help="Replace existing FAQs instead of appending")
    ap.add_argument("--max", type=int, default=200, help="Max FAQs to keep")
    args = ap.parse_args()

    brand_path = Path(args.brand_file) if args.brand_file else Path("services/tier1_faq/brands") / f"{args.company_id}.json"

    html = fetch_html(args.url)
    soup = BeautifulSoup(html, "lxml")

    faqs = []
    faqs += extract_elementor_accordion(soup, args.url)
    faqs += extract_heading_blocks(soup, args.url)
    faqs += extract_details_summary(soup, args.url)

    faqs = dedupe_faqs(faqs)
    if not faqs:
        print("No FAQs found. You may need a different selector for this site.", file=sys.stderr)
        sys.exit(2)

    # Load and merge into brand JSON
    brand = load_brand(brand_path)
    brand["name"] = brand.get("name") or args.company_id
    brand.setdefault("links", {})
    brand["links"]["faq"] = args.url

    if args.replace or not brand.get("faqs"):
        brand["faqs"] = faqs[: args.max]
    else:
        # append & dedupe against existing
        existing = brand.get("faqs", [])
        merged = dedupe_faqs(existing + faqs)
        brand["faqs"] = merged[: args.max]

    save_brand(brand_path, brand)
    print(f"Imported {len(brand['faqs'])} FAQs into {brand_path}")

if __name__ == "__main__":
    main()
