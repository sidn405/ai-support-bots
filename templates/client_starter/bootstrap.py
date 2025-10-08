"""Bootstrap a new client brand for Tier 1.
Creates services/tier1_faq/brands/<company_id>.json
Run: python templates/client_starter/bootstrap.py
"""
import json, os, re
from pathlib import Path


BRANDS_DIR = Path("services/tier1_faq/brands")
BRANDS_DIR.mkdir(parents=True, exist_ok=True)


print("\n=== Tier 1 Brand Bootstrap ===")
name = input("Company name (e.g., GreenGlow Skincare): ").strip()
bot_name = input("Bot name (e.g., Gloria): ").strip() or "Support Bot"
company_id = input("Company id (slug, e.g., greenglow): ").strip().lower()
if not company_id:
    # derive from name
    company_id = re.sub(r"[^a-z0-9]+", "", name.lower())[:20] or "brand"
    
links = {}
print("Enter common links (optional). Press enter to skip.")
for key in ["faq", "track", "returns", "menu", "delivery", "book", "catalog", "reset"]:
    val = input(f" {key} URL: ").strip()
    if val:
        links[key] = val
        
welcome = input("Welcome message (or enter for default): ").strip() or f"Hi! I’m {bot_name}. Ask me anything!"


faqs = []
print("\nAdd FAQs (q/a). Leave question empty to finish.")
while True:
    q = input(" Q: ").strip()
    if not q:
        break
    a = input(" A (supports {placeholders} like {faq}): ").strip()
    faqs.append({"q": q, "a": a})
    
patterns = []
print("\nAdd regex patterns → quick answers (optional). Leave pattern empty to finish.")
while True:
    p = input(" Pattern (regex): ").strip()
    if not p:
        break
    t = input(" Template answer: ").strip()
    patterns.append([p, t])
    
brand = {
    "name": name,
    "bot_name": bot_name,
    "welcome": welcome,
    "links": links,
    "faqs": faqs or [{"q": "What do you do?", "a": "We help customers with quick answers."}],
    "patterns": patterns,
}


path = BRANDS_DIR / f"{company_id}.json"
with open(path, "w", encoding="utf-8") as f:
    json.dump(brand, f, ensure_ascii=False, indent=2)


print(f"\n✅ Created brand file: {path}")
print("Run Tier 1 app and visit /widget?company_id=" + company_id)