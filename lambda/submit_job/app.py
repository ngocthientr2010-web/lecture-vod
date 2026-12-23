"""Lambda submit-job: kich hoat boi S3 event (ObjectCreated) tren bucket raw.

Key co dang <videoId>/<ten file>. Lambda gui job len AWS Batch va cap nhat
trang thai PROCESSING trong DynamoDB.
"""
import os
import urllib.parse
from datetime import datetime, timezone

import boto3

JOB_QUEUE = os.environ["JOB_QUEUE"]
JOB_DEFINITION = os.environ["JOB_DEFINITION"]
HLS_BUCKET = os.environ["HLS_BUCKET"]
VIDEOS_TABLE = os.environ["VIDEOS_TABLE"]

batch = boto3.client("batch")
table = boto3.resource("dynamodb").Table(VIDEOS_TABLE)


def handler(event, context):
    for record in event["Records"]:
        bucket = record["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])
        if "/" not in key:
            print(f"Bo qua key khong hop le: {key}")
            continue
        video_id = key.split("/")[0]

        if "Item" not in table.get_item(Key={"videoId": video_id}):
            print(f"Bo qua: chua co ban ghi cho videoId={video_id}")
            continue

        job = batch.submit_job(
            jobName=f"transcode-{video_id}",
            jobQueue=JOB_QUEUE,
            jobDefinition=JOB_DEFINITION,
            containerOverrides={"environment": [
                {"name": "VIDEO_ID", "value": video_id},
                {"name": "RAW_BUCKET", "value": bucket},
                {"name": "RAW_KEY", "value": key},
                {"name": "HLS_BUCKET", "value": HLS_BUCKET},
                {"name": "VIDEOS_TABLE", "value": VIDEOS_TABLE},
            ]},
        )
        table.update_item(
            Key={"videoId": video_id},
            UpdateExpression="SET #s = :s, jobId = :j, updatedAt = :u",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":s": "PROCESSING",
                ":j": job["jobId"],
                ":u": datetime.now(timezone.utc).isoformat(),
            },
        )
        print(f"Submitted job {job['jobId']} cho video {video_id}")