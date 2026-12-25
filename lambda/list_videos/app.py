"""Lambda list-videos.

GET /videos        -> danh muc video da san sang (status READY), moi nhat truoc
GET /videos/{id}   -> chi tiet mot video (moi trang thai, de trang upload theo doi tien do)
"""
import json
import os
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Attr

table = boto3.resource("dynamodb").Table(os.environ["VIDEOS_TABLE"])

# Chi tra cac truong cong khai (khong lo rawKey, jobId, error)
PUBLIC_FIELDS = ["videoId", "title", "status", "duration", "renditions", "createdAt", "viewCount"]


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


def public(item):
    return {k: item[k] for k in PUBLIC_FIELDS if k in item}


def handler(event, context):
    route = event["routeKey"]

    if route == "GET /videos":
        items, kwargs = [], {"FilterExpression": Attr("status").eq("READY")}
        while True:
            page = table.scan(**kwargs)
            items.extend(page["Items"])
            if "LastEvaluatedKey" not in page:
                break
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
        items.sort(key=lambda i: i.get("createdAt", ""), reverse=True)
        return response(200, {"videos": [public(i) for i in items]})

    if route == "GET /videos/{id}":
        video_id = event["pathParameters"]["id"]
        item = table.get_item(Key={"videoId": video_id}).get("Item")
        if not item:
            return response(404, {"error": "Khong tim thay video"})
        return response(200, public(item))

    return response(404, {"error": "Route khong ho tro"})