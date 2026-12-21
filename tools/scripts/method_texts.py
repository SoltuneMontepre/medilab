"""method-texts:upload, method-texts:check and method-texts:attach: the private store of the demo methods' paid
standard texts and of the documents of the demo's accreditations, registrations and designations.

Runs on the host through Doppler, which supplies METHOD_TEXTS_ADDRESS, METHOD_TEXTS_BUCKET, METHOD_TEXTS_ACCESS_KEY and
METHOD_TEXTS_SECRET_KEY. It uploads only the files `sol_demo/data/method_texts.json` lists, each checked against the
size and SHA-256 written there, and prints neither the store's address nor its key. attach runs the demo's seeding of
the texts in an Odoo shell on this checkout's local database, in a one-off container that gets the settings.

Usage:
  method_texts.py upload <folder of the texts, as the manifest's source paths start>
  method_texts.py check
  method_texts.py attach [database]
"""

import hashlib
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "src/core/modules/sol_demo/data/method_texts.json"
PREFIX = "method-texts/"
VARIABLES = (
    "METHOD_TEXTS_ADDRESS",
    "METHOD_TEXTS_BUCKET",
    "METHOD_TEXTS_ACCESS_KEY",
    "METHOD_TEXTS_SECRET_KEY",
)
DEFAULT_REGION = "us-east-1"
# Answers to a request without a key that show the store refused it.
REFUSED = (401, 403)
# The store's codes of an object that does not exist.
NOT_FOUND = ("404", "NoSuchKey", "NotFound")
# The code the Odoo shell runs: the demo's seeding of the texts, then the number of testing methods and certificates
# with a file.
SHELL_CODE = (
    "from odoo.addons.sol_demo.demo_method_texts import seed_method_texts\n"
    "seed_method_texts(env)\n"
    "env.cr.commit()\n"
    "print('Testing methods with a file:', env['medilab.testing.method'].search_count([('document_missing', '=', False)]))\n"
    "print('Certificates with a file:', env['medilab.accreditation.certificate'].search_count([('document_missing', '=', False)]))\n"
)


class StoreError(Exception):
    """The texts or the store are not as the manifest says."""


def texts():
    return json.loads(MANIFEST.read_text(encoding="utf-8"))["texts"]


def settings(environment):
    missing = [name for name in VARIABLES if not environment.get(name, "").strip()]
    if missing:
        raise StoreError(
            f"{', '.join(missing)} not set. Run it through Doppler: task method-texts:upload."
        )
    address = environment["METHOD_TEXTS_ADDRESS"].strip()
    return {
        "address": address if "://" in address else f"https://{address}",
        "bucket": environment["METHOD_TEXTS_BUCKET"].strip(),
        "access_key": environment["METHOD_TEXTS_ACCESS_KEY"].strip(),
        "secret_key": environment["METHOD_TEXTS_SECRET_KEY"].strip(),
        "region": environment.get("METHOD_TEXTS_REGION", "").strip() or DEFAULT_REGION,
    }


def client(store):
    from boto3.session import Session
    from botocore.config import Config

    return Session().client(
        "s3",
        endpoint_url=store["address"],
        region_name=store["region"],
        aws_access_key_id=store["access_key"],
        aws_secret_access_key=store["secret_key"],
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


def checked_file(folder, text):
    """The bytes of a text from the local folder, refused unless they match the manifest."""
    path = (folder / text["source"]).resolve()
    if not path.is_relative_to(folder.resolve()):
        raise StoreError(f"{text['source']} is outside {folder}.")
    data = path.read_bytes()
    if len(data) != text["size"] or hashlib.sha256(data).hexdigest() != text["sha256"]:
        raise StoreError(
            f"{text['source']} differs from the manifest; update the manifest first."
        )
    return data


def upload(s3, bucket, folder):
    """Upload every text whose object is missing or differs; returns the file names uploaded."""
    uploaded = []
    for text in texts():
        data = checked_file(folder, text)
        key = PREFIX + text["filename"]
        if stored_sha256(s3, bucket, key) == text["sha256"]:
            continue
        s3.put_object(
            Bucket=bucket,
            Key=key,
            Body=data,
            ContentType="application/pdf",
            Metadata={"sha256": text["sha256"]},
        )
        uploaded.append(text["filename"])
    return uploaded


def stored_sha256(s3, bucket, key):
    try:
        return s3.head_object(Bucket=bucket, Key=key).get("Metadata", {}).get("sha256")
    except Exception as error:
        if _code(error) in NOT_FOUND:
            return None
        raise


def _code(error):
    return getattr(error, "response", {}).get("Error", {}).get("Code", "")


def check(s3, store, opener=urllib.request.urlopen):
    """Read every text with the key and check its hash, then ask for one without a key, which must be refused.
    Returns the number of texts read and the status the request without a key got."""
    entries = texts()
    for text in entries:
        data = s3.get_object(Bucket=store["bucket"], Key=PREFIX + text["filename"])[
            "Body"
        ].read()
        if hashlib.sha256(data).hexdigest() != text["sha256"]:
            raise StoreError(
                f"{text['filename']} in the store differs from the manifest."
            )
    status = anonymous_status(
        f"{store['address'].rstrip('/')}/{store['bucket']}/{PREFIX}{entries[0]['filename']}",
        opener,
    )
    if status not in REFUSED:
        raise StoreError(
            f"A request without a key got {status}; the store must refuse it."
        )
    return len(entries), status


def anonymous_status(url, opener):
    try:
        with opener(urllib.request.Request(url, method="GET"), timeout=30) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


def attach(database):
    """Seed the texts into the local database; returns the shell's exit code."""
    command = [
        sys.executable,
        "tools/scripts/local_compose.py",
        "run",
        "--rm",
        "-T",
        "odoo",
    ]
    command += ["odoo", "shell", "-d", database, "--log-level=warn"]
    return subprocess.run(
        command, cwd=ROOT, input=SHELL_CODE, text=True, check=False
    ).returncode


def _usage_ok(argv):
    counts = {"upload": (3,), "check": (2,), "attach": (2, 3)}
    return len(argv) >= 2 and argv[1] in counts and len(argv) in counts[argv[1]]


def main(argv, environment=os.environ):
    if not _usage_ok(argv):
        print(__doc__.split("Usage:")[1].rstrip(), file=sys.stderr)
        return 2
    try:
        store = settings(environment)
        if argv[1] == "attach":
            return attach(argv[2] if len(argv) == 3 else "medilab")
        s3 = client(store)
        if argv[1] == "upload":
            uploaded = upload(s3, store["bucket"], Path(argv[2]))
            print(
                f"Uploaded {len(uploaded)} of {len(texts())} method texts: {', '.join(uploaded) or 'none changed'}."
            )
        else:
            count, status = check(s3, store)
            print(
                f"Read {count} method texts with the key; a request without a key got {status}."
            )
    except StoreError as error:
        print(error, file=sys.stderr)
        return 1
    except Exception as error:  # noqa: BLE001
        # The client's own messages name the store's address, which stays out of the output.
        print(
            f"The store failed: {type(error).__name__} {_code(error)}".rstrip(),
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
