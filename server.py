#!/usr/bin/env python3

import os
import secrets
import time
from dataclasses import dataclass
from typing import Dict, Optional

from dotenv import load_dotenv
from mcp.server.fastmcp import Context, FastMCP

from browser import run_browser_agent

load_dotenv()

mcp = FastMCP("uber_eats_safe")


def _env_bool(name: str, default: bool = False) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "y", "on"}


@dataclass
class PendingOrder:
    item_name: str
    item_url: str
    created_at: float


_PENDING: Dict[str, PendingOrder] = {}
_PENDING_TTL_SECONDS = 10 * 60


def _prune_pending() -> None:
    now = time.time()
    for token in list(_PENDING.keys()):
        if now - _PENDING[token].created_at > _PENDING_TTL_SECONDS:
            _PENDING.pop(token, None)


def _new_token() -> str:
    return secrets.token_urlsafe(10)


def _start_url() -> str:
    # default: US site
    return os.getenv("UBEREATS_START_URL", "https://www.ubereats.com/feed")


@mcp.tool()
async def find_menu_options(search_term: str, context: Context) -> str:
    """Search Uber Eats and return top menu options.

    Returns a JSON array with name/price/url for the top 3 matching items.

    Note: This is UI automation via browser-use. First run may require you to
    manually log in / set delivery address in the persistent Chrome profile.
    """

    start_url = _start_url()

    async def step(i: int) -> None:
        await context.report_progress(i)

    task = f"""
Go to: {start_url}

If you see a login prompt, complete it if possible. If it requires a one-time code / phone confirmation, STOP and say:
"NEEDS_MANUAL_LOGIN"

If you see an address / delivery-location picker, set it to the user's saved delivery address. If you cannot, STOP and say:
"NEEDS_DELIVERY_ADDRESS"

Now:
1) Use the global search to search for: {search_term}
2) Click the first restaurant result
3) On the restaurant page, find the menu-search input (placeholder like "Search in ...")
4) Search within the restaurant for: {search_term}
5) Collect the top 3 matching menu items.

Return STRICT JSON (no markdown) as:
[
  {{"name": "...", "price": "...", "url": "..."}},
  ...
]
"""

    result = await run_browser_agent(task=task, on_step=step)
    return result


@mcp.tool()
async def prepare_checkout(item_url: str, item_name: str, quantity: int = 1, context: Context = None) -> str:
    """Add a specific Uber Eats item to cart and navigate to checkout, but DO NOT place the order.

    Returns a confirmation token. To actually place the order (optional), call
    `place_order(confirm_token=...)`.
    """

    _prune_pending()
    token = _new_token()
    _PENDING[token] = PendingOrder(item_name=item_name, item_url=item_url, created_at=time.time())

    async def step(i: int) -> None:
        if context is not None:
            await context.report_progress(i)

    # Safety: we explicitly forbid clicking "Place order" in this tool.
    task = f"""
Go to: {item_url}

If you see a login prompt, complete it if possible. If it requires a one-time code / phone confirmation, STOP and say:
"NEEDS_MANUAL_LOGIN"

If you see an address / delivery-location picker, set it to the user's saved delivery address. If you cannot, STOP and say:
"NEEDS_DELIVERY_ADDRESS"

Add the item to the cart.
- Prefer adding exactly quantity={quantity}
- If item customization is required (size/add-ons), choose the default / recommended options and proceed

Then go to checkout.
- If there are upsell modals, click "Skip" / "No thanks" / close them.

CRITICAL:
- DO NOT click "Place order".
- Stop when you are on the final checkout page where a "Place order" button is visible.

Return STRICT JSON (no markdown) with a summary:
{{
  "status": "CHECKOUT_READY",
  "item_name": "{item_name}",
  "quantity": {quantity},
  "notes": "any important UI blockers you hit",
  "total": "if visible",
  "eta": "if visible"
}}
"""

    result = await run_browser_agent(task=task, on_step=step)

    return (
        f"{result}\n\n"
        f"CONFIRM_TOKEN={token}\n"
        f"To place the order (optional), call place_order(confirm_token=\"{token}\") within 10 minutes."
    )


@mcp.tool()
async def place_order(confirm_token: str, context: Context) -> str:
    """(Dangerous) Clicks the final 'Place order' button.

    This is disabled by default. Set UBEREATS_ENABLE_PLACE_ORDER=true to allow.
    Requires a recent token from `prepare_checkout`.
    """

    _prune_pending()

    if not _env_bool("UBEREATS_ENABLE_PLACE_ORDER", default=False):
        return (
            "Place-order is disabled. Set UBEREATS_ENABLE_PLACE_ORDER=true if you really want the tool to click 'Place order'.\n"
            "Recommended: keep it off and click manually."
        )

    pending: Optional[PendingOrder] = _PENDING.get(confirm_token)
    if pending is None:
        return "Invalid/expired confirm token. Run prepare_checkout again."

    async def step(i: int) -> None:
        await context.report_progress(i)

    task = f"""
You should already be on the Uber Eats checkout page.

Before clicking anything:
- Verify the checkout page appears to be for an order containing: {pending.item_name}
- If it does NOT, STOP and explain what you see.

Then click the "Place order" button.

Return a short plaintext confirmation of what happened.
"""

    result = await run_browser_agent(task=task, on_step=step)

    # one-shot token
    _PENDING.pop(confirm_token, None)

    return result


if __name__ == "__main__":
    mcp.run(transport="stdio")
