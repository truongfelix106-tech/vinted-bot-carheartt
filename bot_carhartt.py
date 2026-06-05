"""
╔══════════════════════════════════════════════════════════════╗
║           CARHARTT VINTED SNIPER BOT v1.0                   ║
║   Targets: Bomber jackets, Detroit jackets,                 ║
║            Yankees collabs, Carhartt WIP                   ║
║   Max Price: £20  |  Must be Carhartt branded               ║
║   No infant/kids clothing                                   ║
╚══════════════════════════════════════════════════════════════╝

HOW TO USE:
  1. pip install requests colorama
  2. Set your Discord webhook URL in DISCORD_WEBHOOK below
  3. Run: python bot_carhartt.py

PROFIT LOGIC (realistic UK resale margins):
  - Carhartt Detroit bomber (bought £12-20) → eBay/Depop £55-90 → net profit £28-55
  - Carhartt WIP jacket     (bought £10-20) → eBay/Depop £45-80 → net profit £18-45
  - Yankees x Carhartt collab (£15-20)      → eBay/Depop £80-150 → net profit £48-110
  - Standard Carhartt (bought £8-20)        → eBay/Depop £30-55  → net profit £5-22
  After fees (~12.69% eBay + £3.50 postage).
  NOTE: Carhartt reworked/patchwork bombers command £70-95 on Depop.
"""

import requests
import time
import json
from datetime import datetime
from colorama import Fore, Style, init

init(autoreset=True)

# ─────────────────────────────────────────────
#  CONFIG
# ─────────────────────────────────────────────
DISCORD_WEBHOOK = "https://discord.com/api/webhooks/1512490388961755256/CMNDZHx0x-gOoDK8ogcYHELr8zMPIZiB96XhmUGcYfqJH-vzlX-7qFhZUD0N9ZUA_kgW"
POLL_INTERVAL   = 12
MAX_PRICE_GBP   = 20.00
DOMAIN          = "www.vinted.co.uk"

# ─────────────────────────────────────────────
#  SEARCH QUERIES
# ─────────────────────────────────────────────
SEARCHES = [
    ("💣 DETROIT BOMBER",   "carhartt detroit jacket",         "HIGH"),
    ("⚾ YANKEES COLLAB",   "carhartt yankees",                "HIGH"),
    ("🧥 CARHARTT BOMBER",  "carhartt bomber jacket",          "HIGH"),
    ("🏗️ CARHARTT WIP",    "carhartt wip jacket",             "HIGH"),
    ("🔧 CARHARTT JACKET",  "carhartt jacket",                 "MED"),
    ("👕 CARHARTT GENERAL", "carhartt",                        "MED"),
]

# Infant block list
BLOCKED_SIZE_KEYWORDS = [
    "baby", "infant", "toddler", "newborn", "0-3", "3-6", "6-9", "6-12",
    "12-18", "18-24", "9-12", "0m", "3m", "6m", "9m", "12m", "18m",
    "age 1", "age 2", "age 3", "age 4", "age 5", "kids", "girls", "boys",
    "children", "child", "junior", "5t", "4t", "3t", "2t", "1t",
]

# Brand must be present
REQUIRED_BRAND_KEYWORDS = ["carhartt"]

# High-value keywords
HIGH_VALUE_KEYWORDS = [
    "yankees", "collab", "detroit", "bomber", "wip", "patchwork", "reworked",
    "vintage", "1990s", "1980s", "sandstone", "duck", "canvas", "arctic",
    "chore", "active", "michigan", "lined", "work", "blanket", "fleece",
]

# ─────────────────────────────────────────────
#  PROFIT ESTIMATOR
# ─────────────────────────────────────────────
RESELL_TABLE = {
    "yankees":    (80,  150),
    "collab":     (70,  130),
    "patchwork":  (70,   95),
    "reworked":   (65,   90),
    "detroit":    (55,   90),
    "bomber":     (50,   85),
    "wip":        (45,   80),
    "chore":      (40,   70),
    "vintage":    (35,   65),
    "canvas":     (35,   60),
    "duck":       (35,   60),
    "default":    (28,   50),
}
EBAY_FEE_RATE = 0.1269
POSTAGE_COST  = 3.95  # heavier items


def estimate_profit(title: str, buy_price: float) -> dict:
    title_lower = title.lower()
    low, high = RESELL_TABLE["default"]
    for kw, (l, h) in RESELL_TABLE.items():
        if kw != "default" and kw in title_lower:
            if h > high:
                low, high = l, h
    net_low  = round(low  * (1 - EBAY_FEE_RATE) - POSTAGE_COST - buy_price, 2)
    net_high = round(high * (1 - EBAY_FEE_RATE) - POSTAGE_COST - buy_price, 2)
    roi_low  = round((net_low  / buy_price) * 100) if buy_price > 0 else 0
    roi_high = round((net_high / buy_price) * 100) if buy_price > 0 else 0
    rating = "🔥 FIRE" if net_low >= 30 else "✅ SOLID" if net_low >= 15 else "⚠️ TIGHT" if net_low >= 5 else "❌ SKIP"
    return {
        "resell_low": low, "resell_high": high,
        "profit_low": net_low, "profit_high": net_high,
        "roi_low": roi_low, "roi_high": roi_high,
        "rating": rating,
    }


# ─────────────────────────────────────────────
#  VINTED API FETCH
# ─────────────────────────────────────────────
HEADERS = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                  "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-GB,en;q=0.9",
    "Referer": f"https://{DOMAIN}/",
    "Origin":  f"https://{DOMAIN}",
}

session = requests.Session()
session.headers.update(HEADERS)
seen_ids: set = set()


def fetch_listings(search_text: str, max_price: float) -> list:
    url = (
        f"https://{DOMAIN}/api/v2/catalog/items"
        f"?search_text={requests.utils.quote(search_text)}"
        f"&price_to={max_price}"
        f"&currency=GBP"
        f"&order=newest_first"
        f"&per_page=30"
        f"&page=1"
    )
    try:
        r = session.get(url, timeout=10)
        if r.status_code == 200:
            return r.json().get("items", [])
        elif r.status_code == 401:
            print(f"{Fore.YELLOW}[AUTH] Refreshing session...")
            session.get(f"https://{DOMAIN}/", timeout=10)
    except Exception as e:
        print(f"{Fore.RED}[ERROR] {e}")
    return []


# ─────────────────────────────────────────────
#  FILTERS
# ─────────────────────────────────────────────
def is_infant(item: dict) -> bool:
    text = (
        (item.get("title") or "") + " " +
        (item.get("description") or "") + " " +
        (item.get("size_title") or "")
    ).lower()
    return any(kw in text for kw in BLOCKED_SIZE_KEYWORDS)


def is_carhartt(item: dict) -> bool:
    title = (item.get("title") or "").lower()
    brand = (item.get("brand_title") or "").lower()
    return any(kw in brand for kw in REQUIRED_BRAND_KEYWORDS) or \
           any(kw in title for kw in REQUIRED_BRAND_KEYWORDS)


# ─────────────────────────────────────────────
#  DISCORD NOTIFICATION
# ─────────────────────────────────────────────
def send_discord(item: dict, label: str, profit: dict):
    price_raw = item.get("price") or {}
    price = float(price_raw["amount"]) if isinstance(price_raw, dict) else float(price_raw or 0)
    title = item.get("title", "Unknown")
    url   = item.get("url") or f"https://{DOMAIN}/items/{item.get('id')}"
    photo = ""
    if item.get("photos"):
        photo = item["photos"][0].get("url") or item["photos"][0].get("full_size_url", "")

    color_map = {"🔥 FIRE": 0xFF4500, "✅ SOLID": 0x00C851, "⚠️ TIGHT": 0xFFBB33, "❌ SKIP": 0xCC0000}
    embed_color = color_map.get(profit["rating"], 0x888888)

    embed = {
        "title": f"{label}  |  £{price:.2f}",
        "description": f"**{title}**\n[🔗 View on Vinted]({url})",
        "color": embed_color,
        "fields": [
            {"name": "💰 Buy Price",    "value": f"£{price:.2f}",                                "inline": True},
            {"name": "📦 Resell Range", "value": f"£{profit['resell_low']}–£{profit['resell_high']} (eBay/Depop)", "inline": True},
            {"name": "📈 Net Profit",   "value": f"£{profit['profit_low']}–£{profit['profit_high']}",              "inline": True},
            {"name": "🎯 ROI",          "value": f"{profit['roi_low']}%–{profit['roi_high']}%",  "inline": True},
            {"name": "⚡ Verdict",      "value": profit["rating"],                              "inline": True},
            {"name": "🏷️ Brand Check",  "value": "✅ Carhartt confirmed",                       "inline": True},
        ],
        "thumbnail": {"url": photo} if photo else {},
        "footer": {"text": f"Carhartt Bot • {datetime.now().strftime('%H:%M:%S')}"},
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }

    payload = {
        "username":   "Carhartt Sniper 🧥",
        "avatar_url": "https://i.imgur.com/4M34hi2.png",
        "embeds": [embed],
    }

    try:
        r = requests.post(DISCORD_WEBHOOK, json=payload, timeout=8)
        if r.status_code not in (200, 204):
            print(f"{Fore.YELLOW}[DISCORD] {r.status_code}")
    except Exception as e:
        print(f"{Fore.RED}[DISCORD ERROR] {e}")


# ─────────────────────────────────────────────
#  MAIN LOOP
# ─────────────────────────────────────────────
def run():
    print(f"\n{Fore.YELLOW}{'═'*60}")
    print(f"{Fore.YELLOW}  🧥  CARHARTT VINTED SNIPER — STARTED")
    print(f"{Fore.YELLOW}  Max Price: £{MAX_PRICE_GBP}  |  Interval: {POLL_INTERVAL}s")
    print(f"{Fore.YELLOW}{'═'*60}\n")

    session.get(f"https://{DOMAIN}/", timeout=10)
    cycle = 0

    while True:
        cycle += 1
        found = 0
        print(f"{Fore.WHITE}[{datetime.now().strftime('%H:%M:%S')}] Cycle #{cycle}...")

        for label, search_text, priority in SEARCHES:
            items = fetch_listings(search_text, MAX_PRICE_GBP)
            for item in items:
                item_id = str(item.get("id", ""))
                if not item_id or item_id in seen_ids:
                    continue
                seen_ids.add(item_id)
                if is_infant(item):
                    continue
                if not is_carhartt(item):
                    continue
                price_raw = item.get("price") or {}
                price = float(price_raw["amount"]) if isinstance(price_raw, dict) else float(price_raw or 0)
                if price <= 0 or price > MAX_PRICE_GBP:
                    continue

                profit = estimate_profit(item.get("title", ""), price)
                found += 1

                verdict_color = Fore.RED if "FIRE" in profit["rating"] else Fore.GREEN if "SOLID" in profit["rating"] else Fore.YELLOW
                print(
                    f"  {verdict_color}{profit['rating']}  {label}  "
                    f"£{price:.2f}  →  profit £{profit['profit_low']}-£{profit['profit_high']}  "
                    f"|  {item.get('title','')[:50]}"
                )
                if DISCORD_WEBHOOK != "YOUR_DISCORD_WEBHOOK_URL_HERE":
                    send_discord(item, label, profit)

            time.sleep(1.5)

        if found == 0:
            print(f"  {Fore.WHITE}No new items this cycle.")
        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    run()
