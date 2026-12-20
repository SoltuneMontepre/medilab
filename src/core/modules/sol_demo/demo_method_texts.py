"""The texts of the demo testing methods whose standards the public repository may not carry.

They are kept in a private store, an S3-compatible bucket reached with a key of its own, and listed in
`data/method_texts.json` with the methods each one belongs to. Seeding downloads each text a method still lacks and
attaches it, so a database installed with the store's settings in its environment shows them like the bundled ones.
Without the settings, as on a contributor's machine or in CI, seeding leaves those methods without a file and says
nothing."""

import hashlib
import json
import logging
import os

from boto3.session import Session
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from odoo.tools import file_open
from odoo.tools.binary import BinaryBytes

from odoo.addons.sol_laboratory.constants.models import MODEL_TESTING_METHOD
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

_logger = logging.getLogger(__name__)

MANIFEST = "sol_demo/data/method_texts.json"
# The texts' folder in the store.
PREFIX = "method-texts/"
# The environment variables that reach the store; without any of the first four, seeding skips the texts.
ADDRESS_VARIABLE = "METHOD_TEXTS_ADDRESS"
BUCKET_VARIABLE = "METHOD_TEXTS_BUCKET"
ACCESS_KEY_VARIABLE = "METHOD_TEXTS_ACCESS_KEY"
SECRET_KEY_VARIABLE = "METHOD_TEXTS_SECRET_KEY"
REGION_VARIABLE = "METHOD_TEXTS_REGION"
DEFAULT_REGION = "us-east-1"
# Seconds to connect and to wait for each read; an install does not wait long for a demo file.
TIMEOUTS = {"connect_timeout": 5, "read_timeout": 30}
# The store's codes of an object that does not exist.
NOT_FOUND = ("404", "NoSuchKey", "NotFound")


def store_settings():
    """The address, bucket and key of the store, or None while any of them is missing or empty."""
    values = {
        name: os.environ.get(name, "").strip()
        for name in (ADDRESS_VARIABLE, BUCKET_VARIABLE, ACCESS_KEY_VARIABLE, SECRET_KEY_VARIABLE)
    }
    if not all(values.values()):
        return None
    address = values[ADDRESS_VARIABLE]
    return {
        "address": address if "://" in address else f"https://{address}",
        "bucket": values[BUCKET_VARIABLE],
        "access_key": values[ACCESS_KEY_VARIABLE],
        "secret_key": values[SECRET_KEY_VARIABLE],
        "region": os.environ.get(REGION_VARIABLE, "").strip() or DEFAULT_REGION,
    }


def store_client(settings):
    return Session().client(
        "s3",
        endpoint_url=settings["address"],
        region_name=settings["region"],
        aws_access_key_id=settings["access_key"],
        aws_secret_access_key=settings["secret_key"],
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            retries={"mode": "standard", "max_attempts": 2},
            **TIMEOUTS,
        ),
    )


def method_texts():
    """The manifest's texts: file name, size, SHA-256 and the XML ids of the methods each belongs to."""
    with file_open(MANIFEST, "r", encoding="utf-8") as file:
        return json.load(file)["texts"]


def seed_method_texts(env):
    """Attach each text in the store to its demo methods that have no file yet."""
    settings = store_settings()
    if settings is None:
        return
    client = store_client(settings)
    methods = env[MODEL_TESTING_METHOD]
    for text in method_texts():
        missing = methods.browse()
        for method_id in text["methods"]:
            method = reference_as(methods, f"sol_demo.{method_id}", raise_if_not_found=False)
            if method and method.document_missing:
                missing |= method
        if not missing:
            continue
        try:
            body = client.get_object(Bucket=settings["bucket"], Key=PREFIX + text["filename"])["Body"]
            data = body.read()
        except ClientError as error:
            if error.response.get("Error", {}).get("Code", "") in NOT_FOUND:
                continue
            _logger.warning("The method texts store refused the demo texts: %s", _code(error))
            return
        except BotoCoreError as error:
            _logger.warning("The method texts store cannot be reached: %s", type(error).__name__)
            return
        if hashlib.sha256(data).hexdigest() != text["sha256"]:
            _logger.warning(
                "The method text %s in the store differs from the manifest; it is not attached.", text["filename"]
            )
            continue
        missing.write(
            {"document_file": BinaryBytes(data, filename=text["filename"]), "document_filename": text["filename"]}
        )


def _code(error):
    return error.response.get("Error", {}).get("Code", "") or type(error).__name__
