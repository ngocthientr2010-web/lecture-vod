"""Lambda views.

POST /videos/{id}/view   -> tang bo dem luot xem (tong + theo ngay), atomic bang ADD
GET  /videos/{id}/stats  -> tong luot xem va luot xem theo ngay
"""
import json
import os
import re
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

videos = boto3.resource("dynamodb").Table(os.environ["VIDEOS_TABLE"])
stats = boto3.resource("dynamodb").Table(os.environ["VIEWSTATS_TABLE"])

ID_RE = re.compile(r"^[A-Za-z0-9]{1,32}$")


def to_json(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    raise TypeError(f"Khong serialize duoc {type(value)}")


def response(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, default=to_json),
    }


def handler(event, context):
    route = event["routeKey"]
    video_id = (event.get("pathParameters") or {}).get("id", "")
    if not ID_RE.match(video_id):
        return response(400, {"error": "videoId khong hop le"})

    if route == "POST /videos/{id}/view":
        try:
            result = videos.update_item(
                Key={"videoId": video_id},
                UpdateExpression="ADD viewCount :one",
                ConditionExpression="attribute_exists(videoId)",
                ExpressionAttributeValues={":one": 1},
                ReturnValues="UPDATED_NEW",
            )
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return response(404, {"error": "Khong tim thay video"})
            raise
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        stats.update_item(
            Key={"videoId": video_id, "date": today},
            UpdateExpression="ADD #v :one",
            ExpressionAttributeNames={"#v": "views"},
            ExpressionAttributeValues={":one": 1},
        )
        return response(200, {"videoId": video_id, "viewCount": result["Attributes"]["viewCount"]})

    if route == "GET /videos/{id}/stats":
        item = videos.get_item(Key={"videoId": video_id}).get("Item")
        if not item:
            return response(404, {"error": "Khong tim thay video"})
        rows = stats.query(KeyConditionExpression=Key("videoId").eq(video_id))["Items"]
        daily = sorted(({"date": r["date"], "views": r.get("views", 0)} for r in rows),
                       key=lambda r: r["date"])
        return response(200, {
            "videoId": video_id,
            "title": item.get("title"),
            "totalViews": item.get("viewCount", 0),
            "daily": daily,
        })

    return response(404, {"error": "Route khong ho tro"})