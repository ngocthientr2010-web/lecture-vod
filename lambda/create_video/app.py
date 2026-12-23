"""Lambda create-video: POST /videos.

Tao ban ghi video (status UPLOADING) trong DynamoDB va tra ve presigned PUT URL
de trinh duyet upload truc tiep len S3 bucket raw.
"""
import json
import os
import uuid
from datetime import datetime, timezone

import boto3
from botocore.config import Config

RAW_BUCKET = os.environ["RAW_BUCKET"]
VIDEOS_TABLE = os.environ["VIDEOS_TABLE"]
UPLOAD_URL_TTL = 900  # giay (15 phut)
ALLOWED_EXT = {".mp4", ".mov", ".mkv", ".webm"}

s3 = boto3.client("s3", region_name="us-east-1", config=Config(signature_version="s3v4"))
table = boto3.resource("dynamodb").Table(VIDEOS_TABLE)


def response(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def handler(event, context):
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return response(400, {"error": "Body phai la JSON hop le"})

    title = str(body.get("title", "")).strip()
    if not title or len(title) > 200:
        return response(400, {"error": "Can truong 'title' (1-200 ky tu)"})

    filename = os.path.basename(str(body.get("filename", "video.mp4")))
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXT:
        return response(400, {"error": f"Dinh dang khong ho tro. Cho phep: {sorted(ALLOWED_EXT)}"})
    content_type = str(body.get("contentType") or "video/mp4")

    video_id = uuid.uuid4().hex[:12]
    raw_key = f"{video_id}/source{ext}"
    now = datetime.now(timezone.utc).isoformat()

    table.put_item(Item={
        "videoId": video_id,
        "title": title,
        "status": "UPLOADING",
        "rawKey": raw_key,
        "viewCount": 0,
        "createdAt": now,
        "updatedAt": now,
    })

    upload_url = s3.generate_presigned_url(
        "put_object",
        Params={"Bucket": RAW_BUCKET, "Key": raw_key, "ContentType": content_type},
        ExpiresIn=UPLOAD_URL_TTL,
    )
    return response(201, {
        "videoId": video_id,
        "uploadUrl": upload_url,
        "contentType": content_type,
        "expiresIn": UPLOAD_URL_TTL,
    })