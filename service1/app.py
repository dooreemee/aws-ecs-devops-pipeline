import os

import boto3
from flask import Flask, jsonify, render_template_string

app = Flask(__name__)

VERSION = os.environ.get("APP_VERSION", "v1")
BUCKET = os.environ.get("ASSETS_BUCKET", "")
REGION = os.environ.get("AWS_REGION", "ap-southeast-2")

s3 = boto3.client("s3", region_name=REGION)

PAGE = """
<!doctype html>
<html>
  <head><title>Service 1</title></head>
  <body style="font-family: sans-serif; max-width: 600px; margin: 40px auto;">
    <h1>Service 1 (frontend) - {{ version }}</h1>
    <p>Files in the assets bucket:</p>
    {% if error %}
      <p style="color: red;">Could not read the bucket: {{ error }}</p>
    {% elif files %}
      <ul>{% for f in files %}<li>{{ f }}</li>{% endfor %}</ul>
    {% else %}
      <p>No files yet.</p>
    {% endif %}
  </body>
</html>
"""


@app.route("/health")
def health():
    return jsonify(status="ok"), 200


@app.route("/")
def home():
    files = []
    error = None
    if BUCKET:
        try:
            resp = s3.list_objects_v2(Bucket=BUCKET, MaxKeys=20)
            files = [obj["Key"] for obj in resp.get("Contents", [])]
        except Exception as exc:  # show the problem on the page for easy debugging
            error = str(exc)
    else:
        error = "ASSETS_BUCKET is not set"
    return render_template_string(PAGE, version=VERSION, files=files, error=error)
