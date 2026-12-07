"""Set up the local laboratory files bucket as the production bucket is: incomplete multipart uploads are aborted after
7 days, Odoo's key creates no bucket, and browsers may put upload parts through presigned addresses from any origin. Also add a bucket the key is not allowed on, so the tests can check that the
key reaches its own bucket only, plus separate buckets for reconciliation, callback and editor HTTP tests. The test shards
share this server, so destructive reconciliation must never use another shard's bucket. These buckets do not exist in
production. Running it again changes nothing.

Garage creates the bucket and the key itself as it starts (`--default-bucket`); this calls its admin API afterwards."""

import base64
import datetime
import hashlib
import hmac
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

ADMIN_URL = os.environ["GARAGE_ADMIN_URL"]
ADMIN_TOKEN = os.environ["GARAGE_ADMIN_TOKEN"]
ACCESS_KEY = os.environ["BUCKET_LABORATORY_ACCESS_KEY"]
SECRET_KEY = os.environ["BUCKET_LABORATORY_SECRET_KEY"]
S3_URL = os.environ.get("GARAGE_S3_URL", "http://garage:3900")
REGION = os.environ.get("BUCKET_LABORATORY_REGION", "garage")
BUCKET = os.environ["BUCKET_LABORATORY_NAME"]
OTHER_BUCKET = os.environ["GARAGE_OTHER_BUCKET"]
RECONCILE_BUCKET = os.environ["GARAGE_RECONCILE_BUCKET"]
CALLBACK_BUCKET = "laboratory-files-callback-http"
EDITOR_BUCKET = "laboratory-files-editor-http"
ABORT_INCOMPLETE_UPLOADS_DAYS = 7


def call(endpoint, query=None, body=None):
    url = f"{ADMIN_URL}/v2/{endpoint}"
    if query:
        url += "?" + urllib.parse.urlencode(query)
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, method="GET" if body is None else "POST")
    request.add_header("Authorization", f"Bearer {ADMIN_TOKEN}")
    request.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


def put_cors(bucket):
    """Let browsers put upload parts from any origin: a presigned address is what authorizes the request."""
    body = (
        b"<CORSConfiguration><CORSRule><AllowedOrigin>*</AllowedOrigin><AllowedMethod>PUT</AllowedMethod>"
        b"<AllowedHeader>*</AllowedHeader><ExposeHeader>ETag</ExposeHeader><MaxAgeSeconds>3600</MaxAgeSeconds>"
        b"</CORSRule></CORSConfiguration>"
    )
    host = urllib.parse.urlparse(S3_URL).netloc
    now = datetime.datetime.now(datetime.UTC)
    stamp, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    payload = hashlib.sha256(body).hexdigest()
    headers = {
        # PutBucketCors requires an MD5 of the body.
        "content-md5": base64.b64encode(hashlib.md5(body).digest()).decode(),  # ruff: ignore[hashlib-insecure-hash-function]
        "host": host,
        "x-amz-content-sha256": payload,
        "x-amz-date": stamp,
    }
    signed = ";".join(headers)
    canonical = "\n".join(
        ["PUT", f"/{bucket}", "cors=", *(f"{name}:{value}" for name, value in headers.items()), "", signed, payload]
    )
    scope = f"{day}/{REGION}/s3/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    key = f"AWS4{SECRET_KEY}".encode()
    for part in (day, REGION, "s3", "aws4_request"):
        key = hmac.new(key, part.encode(), hashlib.sha256).digest()
    signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    request = urllib.request.Request(f"{S3_URL}/{bucket}?cors=", data=body, method="PUT")
    for name, value in headers.items():
        request.add_header(name, value)
    request.add_header(
        "Authorization",
        f"AWS4-HMAC-SHA256 Credential={ACCESS_KEY}/{scope}, SignedHeaders={signed}, Signature={signature}",
    )
    with urllib.request.urlopen(request, timeout=10):
        pass


def bucket_id(alias):
    try:
        return call("GetBucketInfo", {"globalAlias": alias})["id"]
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def main():
    bucket = bucket_id(BUCKET)
    if not bucket:
        sys.exit(f"Garage has no bucket {BUCKET}; it creates it as it starts with --default-bucket.")
    call(
        "UpdateBucket",
        {"id": bucket},
        {
            "lifecycleRules": [
                {
                    "ID": "abort-incomplete-uploads",
                    "Status": "Enabled",
                    "Filter": {"Prefix": ""},
                    "AbortIncompleteMultipartUpload": {"DaysAfterInitiation": ABORT_INCOMPLETE_UPLOADS_DAYS},
                }
            ]
        },
    )
    call("UpdateKey", {"id": ACCESS_KEY}, {"deny": {"createBucket": True}})
    put_cors(BUCKET)
    if not bucket_id(OTHER_BUCKET):
        call("CreateBucket", body={"globalAlias": OTHER_BUCKET})
    permissions = {"read": True, "write": True, "owner": False}
    for alias in (RECONCILE_BUCKET, CALLBACK_BUCKET, EDITOR_BUCKET):
        test_bucket = bucket_id(alias) or call("CreateBucket", body={"globalAlias": alias})["id"]
        call("AllowBucketKey", body={"bucketId": test_bucket, "accessKeyId": ACCESS_KEY, "permissions": permissions})
    print(
        f"Bucket {BUCKET} is set up; {OTHER_BUCKET} exists without access for {ACCESS_KEY}, "
        f"and {RECONCILE_BUCKET}, {CALLBACK_BUCKET}, {EDITOR_BUCKET} with read and write access for it."
    )


if __name__ == "__main__":
    main()
