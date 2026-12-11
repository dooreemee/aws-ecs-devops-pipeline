"""S3 -> Google Cloud Storage copy, authenticated through Microsoft Entra ID.

Chain (same as the manual Stage 11 test):
  1. Entra token (client credentials, secret read from Secrets Manager)
  2. Google STS: exchange the Entra token through the workload identity pool
  3. Google IAM Credentials: impersonate the s3-copy-sa service account
  4. Upload the object to the Google bucket
Only the Python standard library and boto3 (already in the Lambda runtime) are used.
"""
import json
import os
import urllib.parse
import urllib.request

import boto3

TENANT_ID = os.environ["ENTRA_TENANT_ID"]
CLIENT_ID = os.environ["ENTRA_CLIENT_ID"]
SECRET_ID = os.environ["SECRET_ID"]
GCP_AUDIENCE = os.environ["GCP_AUDIENCE"]
GCP_SERVICE_ACCOUNT = os.environ["GCP_SERVICE_ACCOUNT"]
GCS_BUCKET = os.environ["GCS_BUCKET"]

s3 = boto3.client("s3")
secrets = boto3.client("secretsmanager")


def _call(url, body, headers):
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def entra_token():
    client_secret = secrets.get_secret_value(SecretId=SECRET_ID)["SecretString"]
    form = urllib.parse.urlencode({
        "client_id": CLIENT_ID,
        "client_secret": client_secret,
        "grant_type": "client_credentials",
        "scope": f"{CLIENT_ID}/.default",
    }).encode()
    url = f"https://login.microsoftonline.com/{TENANT_ID}/oauth2/v2.0/token"
    return _call(url, form, {"Content-Type": "application/x-www-form-urlencoded"})["access_token"]


def google_federated_token(entra_jwt):
    body = json.dumps({
        "grantType": "urn:ietf:params:oauth:grant-type:token-exchange",
        "audience": GCP_AUDIENCE,
        "scope": "https://www.googleapis.com/auth/cloud-platform",
        "requestedTokenType": "urn:ietf:params:oauth:token-type:access_token",
        "subjectToken": entra_jwt,
        "subjectTokenType": "urn:ietf:params:oauth:token-type:jwt",
    }).encode()
    return _call("https://sts.googleapis.com/v1/token", body,
                 {"Content-Type": "application/json"})["access_token"]


def google_service_account_token(federated):
    url = ("https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/"
           f"{GCP_SERVICE_ACCOUNT}:generateAccessToken")
    body = json.dumps({"scope": ["https://www.googleapis.com/auth/devstorage.read_write"]}).encode()
    return _call(url, body, {"Content-Type": "application/json",
                             "Authorization": f"Bearer {federated}"})["accessToken"]


def upload(token, name, data, content_type):
    url = (f"https://storage.googleapis.com/upload/storage/v1/b/{GCS_BUCKET}/o"
           f"?uploadType=media&name={urllib.parse.quote(name, safe='')}")
    return _call(url, data, {"Content-Type": content_type or "application/octet-stream",
                             "Authorization": f"Bearer {token}"})


def handler(event, context):
    token = google_service_account_token(google_federated_token(entra_token()))
    copied = []
    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])
        obj = s3.get_object(Bucket=bucket, Key=key)
        upload(token, key, obj["Body"].read(), obj.get("ContentType"))
        print(f"copied s3://{bucket}/{key} -> gs://{GCS_BUCKET}/{key}")
        copied.append(key)
    return {"copied": copied}
