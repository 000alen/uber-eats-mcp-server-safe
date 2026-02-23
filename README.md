# Uber Eats MCP Server (safe fork)

This is a **safer** MCP proof-of-concept for driving Uber Eats via an agentic browser (via `browser-use`).

What’s different vs the original POC:
- defaults to **US URLs** (`https://www.ubereats.com/feed`)
- uses a **persistent Chrome profile** (`UBEREATS_USER_DATA_DIR`) so login + delivery address + cart can persist
- `prepare_checkout(...)` **stops at checkout** and returns a **confirm token**
- `place_order(...)` is **disabled by default** (requires `UBEREATS_ENABLE_PLACE_ORDER=true`)

This is still UI automation, so it can break on:
- CAPTCHA / bot checks
- login/2FA prompts
- UI changes / upsells / location picker quirks

## Prerequisites

- Python 3.12+
- An Anthropic API key (or configure `browser-use` for another provider)

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install

cp .env.example .env
# edit .env
```

### Recommended env vars

- `ANTHROPIC_API_KEY=...`
- `UBEREATS_USER_DATA_DIR=./.chrome-profile` (keeps session/cookies)
- `UBEREATS_HEADLESS=false` (so you can manually complete login if needed)
- `UBEREATS_START_URL=https://www.ubereats.com/feed`

Optional / dangerous:
- `UBEREATS_ENABLE_PLACE_ORDER=true` (allows the tool to click the final “Place order” button)

## Run

```bash
python server.py
```

(or via MCP inspector)

```bash
mcp dev server.py
```

## Tools

- `find_menu_options(search_term)` → returns top 3 matching items (name/price/url)
- `prepare_checkout(item_url, item_name, quantity=1)` → adds to cart, goes to checkout, **does not place order**, returns `CONFIRM_TOKEN=...`
- `place_order(confirm_token)` → (disabled by default) clicks **Place order**
