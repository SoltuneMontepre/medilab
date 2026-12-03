"""brevo:webhook: create or update Brevo's transactional webhook that reports delivery events to Odoo.

Runs on the host through Doppler, which supplies BREVO_API_KEY and BREVO_WEBHOOK_TOKEN. Brevo sends each event to the
URL with the token as its bearer token, which Odoo compares with its own BREVO_WEBHOOK_TOKEN.

Usage: brevo_webhook.py <webhook URL>
"""

import json
import os
import sys
import urllib.error
import urllib.request

API_URL = "https://api.brevo.com/v3/webhooks"
KEYS = ("BREVO_API_KEY", "BREVO_WEBHOOK_TOKEN")
DESCRIPTION = "Medilab delivery events"
EVENTS = [
    "request",
    "delivered",
    "opened",
    "softBounce",
    "hardBounce",
    "invalid",
    "blocked",
    "deferred",
    "spam",
]


class BrevoError(Exception):
    pass


def call(method, url, api_key, body=None):
    """Send one request to Brevo's API and return its JSON answer."""
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={"Accept": "application/json", "Content-Type": "application/json", "api-key": api_key},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        try:
            answer = json.loads(error.read() or b"{}")
        except ValueError:
            answer = {}
        raise BrevoError(
            f"{error.code} {answer.get('code') or ''} {answer.get('message') or error.reason}".strip()
        ) from error


def register(webhook_url, api_key, token):
    """Update the transactional webhook already pointing at the URL, or create it. Returns what was done."""
    body = {
        "description": DESCRIPTION,
        "url": webhook_url,
        "events": EVENTS,
        "auth": {"type": "bearer", "token": token},
    }
    webhooks = call("GET", f"{API_URL}?type=transactional", api_key).get("webhooks") or []
    existing = next((webhook for webhook in webhooks if webhook.get("url") == webhook_url), None)
    if existing:
        call("PUT", f"{API_URL}/{existing['id']}", api_key, body)
        return "updated"
    call("POST", API_URL, api_key, {**body, "type": "transactional"})
    return "created"


def main(argv):
    if len(argv) != 2 or not argv[1].startswith("https://"):
        print("Usage: brevo_webhook.py <https webhook URL>", file=sys.stderr)
        return 2
    missing = [key for key in KEYS if not os.environ.get(key)]
    if missing:
        print(
            f"{', '.join(missing)} not set. Fill them in Doppler and run it through Doppler: task brevo:webhook.",
            file=sys.stderr,
        )
        return 1
    try:
        done = register(argv[1], *(os.environ[key] for key in KEYS))
    except BrevoError as error:
        print(f"Brevo refused the webhook {argv[1]}: {error}", file=sys.stderr)
        return 1
    print(f"Brevo {done} the transactional webhook {argv[1]}.")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")
    sys.exit(main(sys.argv))
