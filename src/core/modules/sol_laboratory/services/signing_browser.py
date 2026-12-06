"""The browser a person signs in on the web, named from the User-Agent of the request as Odoo's device log reads it."""

from odoo.http import request
from odoo.tools._vendor.useragents import UserAgent

# Longest User-Agent kept as it is when it names no browser the parser knows.
MAX_USER_AGENT_LENGTH = 255
# Names of the parser that read wrong when only capitalized.
DISPLAY_NAMES = {
    "chromeos": "ChromeOS",
    "ipad": "iPad",
    "iphone": "iPhone",
    "macos": "macOS",
    "msie": "Internet Explorer",
}


def _display(name):
    return DISPLAY_NAMES.get(name) or name.title()


def browser_name(user_agent):
    """The browser, its version and its platform, such as "Chrome 131.0.0.0 (Windows)"; the User-Agent itself when the
    parser knows no browser in it, and False when it is empty."""
    agent = UserAgent(user_agent or "")
    if not agent.browser:
        return (user_agent or "")[:MAX_USER_AGENT_LENGTH] or False
    browser = " ".join(filter(None, (_display(agent.browser), agent.version)))
    return f"{browser} ({_display(agent.platform)})" if agent.platform else browser


def request_browser():
    """The browser of the web request being served; False outside a request, such as in a scheduled job."""
    if not request:
        return False
    return browser_name(request.httprequest.headers.get("User-Agent"))
