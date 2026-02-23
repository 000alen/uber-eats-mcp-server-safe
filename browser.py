import asyncio
import inspect
import os
import warnings
from typing import Any, Awaitable, Callable, Optional

from dotenv import load_dotenv

# browser-use (modern API)
from browser_use import Agent, Browser, ChatAnthropic

load_dotenv()
warnings.filterwarnings("ignore")

# NOTE:
# - We keep a SINGLE Browser session alive so login + cart state persists across tool calls.
# - MCP uses stdio transport, so any stray logs can break the protocol. Keep logging minimal.

_BROWSER: Optional[Browser] = None
_BROWSER_LOCK = asyncio.Lock()
_LLM = None


def _env_bool(name: str, default: bool = False) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "y", "on"}


def _get_browser() -> Browser:
    global _BROWSER
    if _BROWSER is not None:
        return _BROWSER

    executable_path = os.getenv(
        "UBEREATS_CHROME_PATH",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    )

    # Persistent Chrome profile directory (cookies/session/cart)
    user_data_dir = os.getenv(
        "UBEREATS_USER_DATA_DIR",
        os.path.join(os.path.dirname(__file__), ".chrome-profile"),
    )

    # Chrome profile directory inside the user_data_dir (usually "Default")
    profile_directory = os.getenv("UBEREATS_PROFILE_DIRECTORY")

    headless = _env_bool("UBEREATS_HEADLESS", default=False)

    _BROWSER = Browser(
        executable_path=executable_path,
        user_data_dir=user_data_dir,
        profile_directory=profile_directory,
        headless=headless,
        keep_alive=True,
    )

    return _BROWSER


def _get_llm() -> Any:
    global _LLM
    if _LLM is not None:
        return _LLM

    # browser-use expects ANTHROPIC_API_KEY in env by default.
    model = os.getenv("UBEREATS_LLM_MODEL", "claude-sonnet-4-6")
    _LLM = ChatAnthropic(model=model)
    return _LLM


async def _maybe_await(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
    res = fn(*args, **kwargs)
    if inspect.isawaitable(res):
        await res


async def run_browser_agent(
    task: str,
    on_step: Callable[[int], Awaitable[None]] | Callable[[int], None] | None = None,
) -> str:
    """Run a browser-use Agent against a shared, persistent Browser session.

    IMPORTANT: This is effectively single-threaded (guarded by a lock) to avoid
    concurrent actions in one shared browser session.
    """

    async with _BROWSER_LOCK:
        browser = _get_browser()
        llm = _get_llm()

        step_counter = 0

        async def step_cb(*_args: Any, **_kwargs: Any) -> None:
            nonlocal step_counter
            step_counter += 1
            if on_step is not None:
                await _maybe_await(on_step, step_counter)

        agent = Agent(
            task=f"perform the following task\n\n{task}",
            browser=browser,
            llm=llm,
            register_new_step_callback=step_cb,
            register_done_callback=None,
        )

        result = await agent.run()
        return result.final_result()
