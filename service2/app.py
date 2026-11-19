import os
import time
import uuid
from decimal import Decimal

import boto3
from flask import Flask, jsonify, request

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
