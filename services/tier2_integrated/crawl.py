from __future__ import annotations
import time, re, os
from collections import deque
from urllib.parse import urljoin, urlparse
from urllib import robotparser
import httpx
from bs4 import BeautifulSoup
from sqlalchemy import text
from .db import engine

UA = os.getenv("CRAWL_UA", "Tier2Bot/1.0 (+support)")
MAX_PAGES_DEFAULT = int(os.getenv("CRAWL_MAX_PAGES", "50"))

def same_host(a: str, b: str) -> bool:
    return urlparse(a).netloc == urlparse(b).netloc

def extract(url: str, html: str):
    soup = BeautifulSoup(html, "lxml")
    title = (soup.title.string or "").strip() if soup.title else ""
    main = (soup.select_one("main") or soup.select_one("article") or
            soup.select_one(".entry-content") or soup.select_one(".post-content") or soup.body)
    # remove nav/footer/aside
    for sel in ["nav","header","footer","aside",".site-footer",".menu",".breadcrumbs"]:
        for el in main.select(sel) if main else []:
            el.decompose()
    text_blocks = [t.get_text(" ", strip=True) for t in main.find_all(["h1","h2","h3","p","li","pre","code","blockquote"])] if main else []
    content = "\n".join([b for b in text_blocks if b])
    # collect links
    links = []
    for a in soup.select("a[href]"):
        href = a.get("href","").strip()
        if href and not href.startswith("#"):
            links.append(urljoin(url, href))
    return title, content, links

def crawl(company_id: str, start_url: str, max_pages: int = MAX_PAGES_DEFAULT, same_host_only: bool = True):
    rp = robotparser.RobotFileParser()
    base = f"{urlparse(start_url).scheme}://{urlparse(start_url).netloc}"
    rp.set_url(urljoin(base, "/robots.txt"))
    try:
        rp.read()
    except Exception:
        pass  # be permissive if robots fails to load; httpx will still respect status codes

    seen, q = set(), deque([start_url])
    added = 0
    with engine.begin() as cx, httpx.Client(headers={"User-Agent": UA}, timeout=20.0) as http:
        while q and added < max_pages:
            url = q.popleft()
            if url in seen: 
                continue
            seen.add(url)
            if same_host_only and not same_host(start_url, url):
                continue
            if rp.default_entry and not rp.can_fetch(UA, url):
                continue
            try:
                r = http.get(url, follow_redirects=True)
                if r.status_code >= 400 or "text/html" not in (r.headers.get("content-type","")):
                    continue
                title, content, links = extract(str(r.url), r.text)
                if not content or len(content) < 200:
                    continue
                cx.execute(text(
                    "INSERT INTO web_docs (company_id, url, title, content) VALUES (:c,:u,:t,:x) ON CONFLICT (url) DO UPDATE SET title=EXCLUDED.title, content=EXCLUDED.content, crawled_at=now()"
                ), {"c": company_id, "u": str(r.url), "t": title, "x": content})
                added += 1
                # enqueue children
                for href in links:
                    if same_host_only and not same_host(start_url, href): 
                        continue
                    if any(href.lower().endswith(ext) for ext in (".jpg",".png",".pdf",".zip",".gif",".svg",".webp",".css",".js")):
                        continue
                    if href not in seen:
                        q.append(href)
                time.sleep(0.2)
            except Exception:
                continue
    return {"pages_indexed": added}
