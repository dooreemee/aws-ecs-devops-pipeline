import os
import time
import uuid
from decimal import Decimal

import boto3
from botocore.exceptions import ClientError
from flask import Flask, Response, jsonify, request

app = Flask(__name__)

VERSION = os.environ.get("APP_VERSION", "v1")
TABLE_NAME = os.environ.get("ORDERS_TABLE", "")
REGION = os.environ.get("AWS_REGION", "ap-southeast-2")

# Restore settings. The target table name is fixed on purpose, so the page can
# only ever create the copy "orders-restored" and never overwrite the live table.
BACKUP_VAULT = os.environ.get("BACKUP_VAULT", "devops-backup-vault")
RESTORE_TABLE = os.environ.get("RESTORE_TABLE", "orders-restored")
RESTORE_ROLE_NAME = os.environ.get("RESTORE_ROLE_NAME", "devops-backup-role")

dynamodb = boto3.resource("dynamodb", region_name=REGION)
ddb_client = boto3.client("dynamodb", region_name=REGION)
backup_client = boto3.client("backup", region_name=REGION)
sts_client = boto3.client("sts", region_name=REGION)

# Only these restore-metadata keys are passed on to AWS Backup.
ALLOWED_META = {"targettablename", "encryptiontype", "kmsmasterkeyarn"}


def clean(item):
    """DynamoDB returns numbers as Decimal; convert so JSON output is tidy."""
    return {k: int(v) if isinstance(v, Decimal) else v for k, v in item.items()}


def get_table():
    return dynamodb.Table(TABLE_NAME)


def aws_error(e, status=502):
    return jsonify(error=e.response.get("Error", {}).get("Message", str(e))), status


@app.route("/health")
def health():
    return jsonify(status="ok"), 200


@app.route("/")
def home():
    return jsonify(service="orders-api", version=VERSION)


@app.route("/orders", methods=["POST"])
def create_order():
    if not TABLE_NAME:
        return jsonify(error="ORDERS_TABLE is not set"), 500
    body = request.get_json(silent=True) or {}
    try:
        quantity = int(body.get("quantity", 1))
    except (TypeError, ValueError):
        return jsonify(error="quantity must be a number"), 400
    item = {
        "order_id": str(uuid.uuid4()),
        "item": str(body.get("item", "unknown")),
        "quantity": quantity,
        "created_at": int(time.time()),
    }
    get_table().put_item(Item=item)
    return jsonify(item), 201


@app.route("/orders", methods=["GET"])
def list_orders():
    if not TABLE_NAME:
        return jsonify(error="ORDERS_TABLE is not set"), 500
    resp = get_table().scan(Limit=50)
    return jsonify([clean(i) for i in resp.get("Items", [])])


@app.route("/orders/<order_id>", methods=["GET"])
def get_order(order_id):
    if not TABLE_NAME:
        return jsonify(error="ORDERS_TABLE is not set"), 500
    resp = get_table().get_item(Key={"order_id": order_id})
    item = resp.get("Item")
    if not item:
        return jsonify(error="order not found"), 404
    return jsonify(clean(item))


@app.route("/orders/<order_id>", methods=["DELETE"])
def delete_order(order_id):
    if not TABLE_NAME:
        return jsonify(error="ORDERS_TABLE is not set"), 500
    get_table().delete_item(Key={"order_id": order_id})
    return jsonify(deleted=order_id), 200


@app.route("/restore", methods=["POST"])
def start_restore():
    """Restore the newest completed backup of the orders table into a NEW table."""
    if not TABLE_NAME:
        return jsonify(error="ORDERS_TABLE is not set"), 500
    try:
        # DynamoDB never restores over an existing table, so stop early and say why.
        try:
            ddb_client.describe_table(TableName=RESTORE_TABLE)
            return jsonify(error=RESTORE_TABLE + " already exists. Delete it first, then try again."), 409
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") != "ResourceNotFoundException":
                raise

        account = sts_client.get_caller_identity()["Account"]
        table_arn = "arn:aws:dynamodb:%s:%s:table/%s" % (REGION, account, TABLE_NAME)
        role_arn = "arn:aws:iam::%s:role/%s" % (account, RESTORE_ROLE_NAME)

        points = backup_client.list_recovery_points_by_backup_vault(
            BackupVaultName=BACKUP_VAULT, ByResourceArn=table_arn
        ).get("RecoveryPoints", [])
        points = [p for p in points if p.get("Status") == "COMPLETED"]
        if not points:
            return jsonify(error="No completed backup of the orders table was found."), 404
        latest = max(points, key=lambda p: p["CreationDate"])
        arn = latest["RecoveryPointArn"]

        meta = backup_client.get_recovery_point_restore_metadata(
            BackupVaultName=BACKUP_VAULT, RecoveryPointArn=arn
        ).get("RestoreMetadata", {})
        meta = {k: v for k, v in meta.items() if k.lower() in ALLOWED_META}
        for k in [k for k in meta if k.lower() == "targettablename"]:
            del meta[k]
        meta["targetTableName"] = RESTORE_TABLE

        job = backup_client.start_restore_job(
            RecoveryPointArn=arn,
            Metadata=meta,
            IamRoleArn=role_arn,
            ResourceType="DynamoDB",
        )
        return jsonify(
            job_id=job["RestoreJobId"],
            backup_created=latest["CreationDate"].isoformat(),
            target_table=RESTORE_TABLE,
        ), 202
    except ClientError as e:
        return aws_error(e)


@app.route("/restore/<job_id>", methods=["GET"])
def restore_status(job_id):
    try:
        job = backup_client.describe_restore_job(RestoreJobId=job_id)
    except ClientError as e:
        return aws_error(e)
    return jsonify(
        status=job.get("Status"),
        percent=job.get("PercentDone"),
        message=job.get("StatusMessage"),
    )


@app.route("/restored", methods=["GET"])
def list_restored():
    """Read-only view of the restored copy."""
    try:
        resp = dynamodb.Table(RESTORE_TABLE).scan(Limit=50)
    except ClientError as e:
        if e.response.get("Error", {}).get("Code") == "ResourceNotFoundException":
            return jsonify(error="no restored table yet"), 404
        return aws_error(e)
    return jsonify([clean(i) for i in resp.get("Items", [])])


PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Orders</title>
<style>
body{font-family:Arial,sans-serif;max-width:560px;margin:40px auto;padding:0 16px}
input{padding:8px;margin-right:6px} button{padding:8px 14px}
li{padding:4px 0} small{color:#666} li button{padding:2px 8px;margin-left:8px}
h3{margin-top:32px;border-top:1px solid #ddd;padding-top:16px}
</style></head><body>
<h2>Orders <small>(service2 __VERSION__)</small></h2>
<form id="f">
  <input id="item" placeholder="Item name" required>
  <input id="qty" type="number" min="1" value="1" style="width:70px">
  <button type="submit">Add</button>
</form>
<p id="msg"></p>
<ul id="list"></ul>

<h3>Restore</h3>
<p><small>Restores the newest completed backup into a new table called orders-restored.
The live table is never overwritten.</small></p>
<button id="restore">Restore latest backup</button>
<p id="rmsg"></p>
<h3>Restored copy <small>(orders-restored)</small></h3>
<ul id="restored"></ul>

<script>
async function load(){
  const r = await fetch('/orders');
  const items = (await r.json()).filter(x => x.item);
  items.sort((a,b)=>b.created_at-a.created_at);
  const ul = document.getElementById('list');
  ul.textContent = '';
  for (const i of items){
    const li = document.createElement('li');
    li.textContent = i.item + ' x ' + i.quantity + ' ';
    const b = document.createElement('button');
    b.textContent = 'Delete';
    b.addEventListener('click', async ()=>{
      const d = await fetch('/orders/' + encodeURIComponent(i.order_id), {method:'DELETE'});
      document.getElementById('msg').textContent = d.ok ? 'Deleted' : 'Error: ' + d.status;
      load();
    });
    li.appendChild(b);
    ul.appendChild(li);
  }
}
async function loadRestored(){
  const ul = document.getElementById('restored');
  ul.textContent = '';
  const r = await fetch('/restored');
  if (!r.ok){
    const li = document.createElement('li');
    li.textContent = 'No restored table yet.';
    ul.appendChild(li);
    return;
  }
  const items = (await r.json()).filter(x => x.item);
  items.sort((a,b)=>b.created_at-a.created_at);
  for (const i of items){
    const li = document.createElement('li');
    li.textContent = i.item + ' x ' + i.quantity;
    ul.appendChild(li);
  }
}
async function pollRestore(id){
  const rmsg = document.getElementById('rmsg');
  const r = await fetch('/restore/' + encodeURIComponent(id));
  const j = await r.json();
  if (!r.ok){ rmsg.textContent = 'Error: ' + (j.error || r.status);
    document.getElementById('restore').disabled = false; return; }
  rmsg.textContent = 'Restore ' + j.status + (j.percent ? ' (' + j.percent + '%)' : '');
  if (j.status === 'COMPLETED'){
    document.getElementById('restore').disabled = false;
    loadRestored(); return;
  }
  if (j.status === 'FAILED' || j.status === 'ABORTED'){
    rmsg.textContent = 'Restore ' + j.status + (j.message ? ': ' + j.message : '');
    document.getElementById('restore').disabled = false; return;
  }
  setTimeout(()=>pollRestore(id), 5000);
}
document.getElementById('restore').addEventListener('click', async ()=>{
  if (!confirm('Start a restore of the latest backup into orders-restored?')) return;
  const rmsg = document.getElementById('rmsg');
  const btn = document.getElementById('restore');
  btn.disabled = true;
  rmsg.textContent = 'Starting restore...';
  const r = await fetch('/restore', {method:'POST'});
  const j = await r.json();
  if (!r.ok){ rmsg.textContent = 'Error: ' + (j.error || r.status); btn.disabled = false; return; }
  rmsg.textContent = 'Restore started from the backup taken at ' + j.backup_created;
  pollRestore(j.job_id);
});
document.getElementById('f').addEventListener('submit', async (e)=>{
  e.preventDefault();
  const body = {item: document.getElementById('item').value,
                quantity: document.getElementById('qty').value};
  const r = await fetch('/orders', {method:'POST',
    headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
  document.getElementById('msg').textContent = r.ok ? 'Saved' : 'Error: ' + r.status;
  document.getElementById('item').value = '';
  load();
});
load();
loadRestored();
</script></body></html>"""


@app.route("/ui")
def ui():
    return Response(PAGE.replace("__VERSION__", VERSION), mimetype="text/html")
