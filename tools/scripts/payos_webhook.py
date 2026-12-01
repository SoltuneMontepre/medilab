"""payos:webhook: register Odoo's webhook URL on the PayOS payment channel of the keys in the environment.

Runs on the host through Doppler, which supplies PAYOS_CLIENT_ID and PAYOS_API_KEY. PayOS sends the URL a signed
sample transfer and saves the URL only when Odoo accepts it.

Usage: payos_webhook.py <webhook URL>
"""

import json
import os
import sys
import urllib.error
import urllib.request

CONFIRM_URL = "https://api-merchant.payos.vn/confirm-webhook"
KEYS = ("PAYOS_CLIENT_ID", "PAYOS_API_KEY")
# PayOS's firewall refuses Python's default user agent.
USER_AGENT = "medilab-payos-webhook"


def confirm_webhook(webhook_url, client_id, api_key):
    """Ask PayOS to check and save the URL. Returns PayOS's code and description."""
    request = urllib.request.Request(
        CONFIRM_URL,
        data=json.dumps({"webhookUrl": webhook_url}).encode(),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
            "x-client-id": client_id,
            "x-api-key": api_key,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            body = json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        try:
            body = json.loads(error.read() or b"{}")
        except ValueError:
            body = {}
        return str(body.get("code") or error.code), body.get("desc") or error.reason
    return str(body.get("code")), body.get("desc")


def main(argv):
    if len(argv) != 2 or not argv[1].startswith("https://"):
        print("Usage: payos_webhook.py <https webhook URL>", file=sys.stderr)
        return 2
    missing = [key for key in KEYS if not os.environ.get(key)]
    if missing:
        print(
            f"{', '.join(missing)} not set. Run it through Doppler: task payos:webhook.",
            file=sys.stderr,
        )
        return 1
    code, description = confirm_webhook(argv[1], *(os.environ[key] for key in KEYS))
    if code != "00":
        print(
            f"PayOS refused the webhook URL {argv[1]}: {code} {description}",
            file=sys.stderr,
        )
        return 1
    print(f"PayOS saved the webhook URL {argv[1]}.")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")
    sys.exit(main(sys.argv))
