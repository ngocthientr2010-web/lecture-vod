"""Lambda get-playlist: viet lai (rewrite) playlist HLS de URL co thoi han.

GET /videos/{id}/master.m3u8
    Doc master playlist tu S3 hls, thay duong dan playlist tung muc chat luong
    bang URL cua chinh API nay.
GET /videos/{id}/{rendition}/index.m3u8
    Doc playlist cua mot muc chat luong, thay ten tung segment (.ts) bang
    presigned URL S3 co thoi han URL_TTL giay.

Segment duoc tai truc tiep tu S3 (khong qua Lambda), het han thi khong truy cap duoc.
"""
import os
import re

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

HLS_BUCKET = os.environ["HLS_BUCKET"]
URL_TTL = int(os.environ.get("URL_TTL", "900"))

ID_RE = re.compile(r"^[A-Za-z0-9]{1,32}$")
RENDITION_RE = re.compile(r"^[0-9]{3,4}p$")

s3 = boto3.client("s3", region_name="us-east-1", config=Config(signature_version="s3v4"))


def reply(status, body, content_type="application/vnd.apple.mpegurl"):
    return {
        "statusCode": status,
        "headers": {"Content-Type": content_type, "Cache-Control": "no-store"},
        "body": body,
    }


def read_text(key):
    obj = s3.get_object(Bucket=HLS_BUCKET, Key=key)
    return obj["Body"].read().decode("utf-8")


def rewrite(playlist, transform):
    """Giu nguyen cac dong '#...', chi doi cac dong la duong dan."""
    out = []
    for line in playlist.splitlines():
        stripped = line.strip()
        out.append(line if not stripped or stripped.startswith("#") else transform(stripped))
    return "\n".join(out) + "\n"


def handler(event, context):
    params = event.get("pathParameters") or {}
    video_id = params.get("id", "")
    rendition = params.get("rendition")

    if not ID_RE.match(video_id):
        return reply(400, "Invalid video id", "text/plain")
    if rendition is not None and not RENDITION_RE.match(rendition):
        return reply(400, "Invalid rendition", "text/plain")

    base_url = f"https://{event['requestContext']['domainName']}"

    try:
        if rendition is None:
            playlist = read_text(f"{video_id}/master.m3u8")
            body = rewrite(playlist, lambda uri: f"{base_url}/videos/{video_id}/{uri}")
        else:
            playlist = read_text(f"{video_id}/{rendition}/index.m3u8")
            body = rewrite(playlist, lambda uri: s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": HLS_BUCKET, "Key": f"{video_id}/{rendition}/{uri}"},
                ExpiresIn=URL_TTL,
            ))
    except ClientError as e:
        if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
            return reply(404, "Playlist not found", "text/plain")
        raise

    return reply(200, body)