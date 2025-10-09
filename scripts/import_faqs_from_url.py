#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, re, sys
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup, NavigableString, Tag

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome Safari"

def fetch_html(url: str, timeout: float = 20.0) -> str:
    r = requests.get(url, headers={"User-Agent": UA}, timeout=timeout)
    r.raise_for_status()
    return r.text

def absolutize_links(root: Tag, base: str) -> None:
    for a in root.find_all("a"):
        href = a.get("href"); text = a.get_text(strip=True)
        if href:
            a.string = f"{text} ({urljoin(base, href)})" if text else urljoin(base, href)

def normalize_ws(s: str) -> str:
    s = re.sub(r"[ \t]+", " ", s); s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()

def textify(el: Tag) -> str:
    for br in el.find_all(["br"]): br.replace_with("\n")
    for block in el.find_all(["p","li","ul","ol","pre","code","blockquote"]): block.append("\n")
    txt = el.get_text("\n", strip=True)
    return normalize_ws(txt)

# -------- in-page extractors -------------------------------------------------
def extract_elementor_accordion(soup: BeautifulSoup, base: str) -> list[dict]:
    out = []
    for it in soup.select(".elementor-accordion .elementor-accordion-item, .elementor-widget-accordion .elementor-accordion-item"):
        q_el = it.select_one(".elementor-tab-title"); a_el = it.select_one(".elementor-tab-content")
        if not q_el or not a_el: continue
        absolutize_links(a_el, base)
        q = normalize_ws(q_el.get_text(" ", strip=True)); a = textify(a_el)
        if q and a: out.append({"q": q, "a": a})
    return out

def extract_bootstrap_accordion(soup: BeautifulSoup, base: str) -> list[dict]:
    out = []
    for item in soup.select(".accordion .accordion-item"):
        q_el = item.select_one(".accordion-header, .accordion-button"); a_el = item.select_one(".accordion-body, .collapse")
        if not q_el or not a_el: continue
        absolutize_links(a_el, base)
        q = normalize_ws(q_el.get_text(" ", strip=True)); a = textify(a_el)
        if q and a: out.append({"q": q, "a": a})
    return out

def extract_divi_toggle(soup: BeautifulSoup, base: str) -> list[dict]:
    out = []
    for t in soup.select(".et_pb_toggle"):
        q_el = t.select_one(".et_pb_toggle_title, h5, h4, h3")
        a_el = t.select_one(".et_pb_toggle_content")
        if not q_el or not a_el:
            continue
        absolutize_links(a_el, base)
        q = normalize_ws(q_el.get_text(" ", strip=True))
        a = textify(a_el)
        if q and a:
            out.append({"q": q, "a": a})
    return out

def extract_generic_toggle(soup: BeautifulSoup, base: str) -> list[dict]:
    out = []
    for item in soup.select(".faq, .faq-item, .toggle, .qa, .question"):
        q_el = item.find(["h2","h3","h4","summary",".title"]); a_el = item.find(class_=re.compile("answer|content|body|desc|text"))
        if not q_el or not a_el: continue
        absolutize_links(a_el, base)
        q = normalize_ws(q_el.get_text(" ", strip=True)); a = textify(a_el)
        if q and a: out.append({"q": q, "a": a})
    return out

# -------- crawl child pages under /faq/ or /knowledgebase/ -------------------
def discover_child_links(index_url: str, soup: BeautifulSoup) -> list[str]:
    host = urlparse(index_url).netloc
    prefixes = ["/faq/", "/knowledgebase/"]
    links = set()
    for a in soup.select("a[href]"):
        href = a.get("href", "").strip()
        if not href or href.startswith("#"): continue
        abs_url = urljoin(index_url, href)
        p = urlparse(abs_url)
        if p.netloc != host: continue
        if any(p.path.startswith(pref) for pref in prefixes) and p.path.rstrip("/") != urlparse(index_url).path.rstrip("/"):
            links.add(abs_url.split("#", 1)[0])
    return sorted(links)

def extract_single_page(url: str) -> dict | None:
    html = fetch_html(url)
    soup = BeautifulSoup(html, "lxml")
    h1 = soup.select_one("h1")
    q = normalize_ws(h1.get_text(" ", strip=True)) if h1 else urlparse(url).path.rsplit("/",1)[-1].replace("-"," ").title()
    content = (soup.select_one("main") or soup.select_one("article") or soup.select_one(".entry-content") or soup.select_one(".post-content") or soup.body)
    if not content: return None
    if h1 and h1 in content.descendants: h1.decompose()
    absolutize_links(content, url)
    a = textify(content)
    a = re.sub(r"Copyright © .*?ServMask Inc\\s*$", "", a, flags=re.I|re.S).strip()
    if len(a) < 30: return None
    return {"q": q, "a": a}

def dedupe(faqs: list[dict]) -> list[dict]:
    seen=set(); out=[]
    for it in faqs:
        k = re.sub(r"\\W+"," ",it["q"]).strip().lower()
        if k in seen: continue
        seen.add(k); out.append(it)
    return out

def load_brand(path: Path) -> dict:
    if not path.exists():
        return {"name": path.stem, "bot_name": "Support Bot", "welcome": "Hi!", "links": {}, "faqs": [], "patterns": []}
    return json.loads(path.read_text(encoding="utf-8"))

def save_brand(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--company-id", required=True)
    ap.add_argument("--brand-file", default=None)
    ap.add_argument("--replace", action="store_true")
    ap.add_argument("--max", type=int, default=300)
    args = ap.parse_args()

    brand_path = Path(args.brand_file) if args.brand_file else Path("services/tier1_faq/brands")/f"{args.company_id}.json"

    index_html = fetch_html(args.url)
    soup = BeautifulSoup(index_html, "lxml")

    faqs = []
    faqs += extract_elementor_accordion(soup, args.url)
    faqs += extract_bootstrap_accordion(soup, args.url)
    faqs += extract_divi_toggle(soup, args.url)
    faqs += extract_generic_toggle(soup, args.url)

    if not faqs:
        for href in discover_child_links(args.url, soup):
            try:
                item = extract_single_page(href)
                if item: faqs.append(item)
            except Exception:
                pass

    faqs = dedupe(faqs)
    if not faqs:
        print("No FAQs found after crawling.", file=sys.stderr)
        sys.exit(2)

    brand = load_brand(brand_path)
    brand["name"] = brand.get("name") or args.company_id
    brand.setdefault("links", {}); brand["links"]["faq"] = args.url
    brand["faqs"] = faqs[:args.max] if (args.replace or not brand.get("faqs")) else dedupe(brand["faqs"] + faqs)[:args.max]
    save_brand(brand_path, brand)
    print(f"Imported {len(brand['faqs'])} FAQs into {brand_path}")

if __name__ == "__main__":
    main()
