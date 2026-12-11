"""Shared Playwright configuration for optional browser tests."""

import os


SUPPORTED_CHANNELS = {"chrome", "msedge"}


def launch_browser(browser_type, *, headless=True):
    """Launch Chromium with an optional installed-browser channel.

    When PLAYWRIGHT_CHANNEL is unset, no channel is passed so Playwright keeps
    its normal bundled-browser behavior. Invalid explicit values fail loudly
    instead of silently running a different browser.
    """
    channel = os.environ.get("PLAYWRIGHT_CHANNEL", "").strip().lower()
    if channel and channel not in SUPPORTED_CHANNELS:
        raise ValueError(
            "PLAYWRIGHT_CHANNEL must be one of: chrome, msedge"
        )

    options = {"headless": headless}
    if channel:
        options["channel"] = channel
    return browser_type.launch(**options)
