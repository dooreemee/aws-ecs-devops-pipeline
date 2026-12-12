import os
import time
import uuid
from decimal import Decimal

import boto3
from flask import Flask, Response, jsonify, request

app = Flask(__name__)

VERSION = os.environ.get("APP_VERSION", "v1")
TABLE_NAME = os.environ.get("ORDERS_TABLE", "")
REGION = os.environ.get("AWS_REGION", "ap-southeast-2")

dynamodb = boto3.resource("dynamodb", region_name=REGION)


def clean(item):
    """DynamoDB returns numbers as Decimal; convert so JSON output is tidy."""
    return {k: int(v) if isinstance(v, Decimal) else v for k, v in item.items()}


def get_table():
    return dynamodb.Table(TABLE_NAME)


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


PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Orders</title>
<style>
body{font-family:Arial,sans-serif;max-width:560px;margin:40px auto;padding:0 16px}
input{padding:8px;margin-right:6px} button{padding:8px 14px}
li{padding:4px 0} small{color:#666} li button{padding:2px 8px;margin-left:8px}
</style></head><body>
<h2>Orders <small>(service2 __VERSION__)</small></h2>
<form id="f">
  <input id="item" placeholder="Item name" required>
  <input id="qty" type="number" min="1" value="1" style="width:70px">
  <button type="submit">Add</button>
</form>
<p id="msg"></p>
<ul id="list"></ul>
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
</script></body></html>"""


@app.route("/ui")
def ui():
    return Response(PAGE.replace("__VERSION__", VERSION), mimetype="text/html")