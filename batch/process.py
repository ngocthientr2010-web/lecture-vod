"""LectureVOD transcoder: chay trong container tren AWS Batch.

Bien moi truong (do Lambda submit-job truyen vao):
  VIDEO_ID, RAW_BUCKET, RAW_KEY, HLS_BUCKET, VIDEOS_TABLE
"""
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from decimal import Decimal

import boto3

VIDEO_ID = os.environ["VIDEO_ID"]
RAW_BUCKET = os.environ["RAW_BUCKET"]
RAW_KEY = os.environ["RAW_KEY"]
HLS_BUCKET = os.environ["HLS_BUCKET"]
VIDEOS_TABLE = os.environ["VIDEOS_TABLE"]

# (chieu cao, video bitrate). Khong upscale: chi lay muc <= chieu cao video goc.
LADDER = [(360, "800k"), (480, "1400k"), (720, "2800k")]

WORK = "/tmp/work"
SRC = os.path.join(WORK, "input")
OUT = os.path.join(WORK, "out")

s3 = boto3.client("s3")
table = boto3.resource("dynamodb").Table(VIDEOS_TABLE)


def now():
    return datetime.now(timezone.utc).isoformat()


def probe(path):
    """Tra ve (chieu cao, thoi luong giay) cua video."""
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=height:format=duration",
        "-of", "json", path,
    ])
    info = json.loads(out)
    return int(info["streams"][0]["height"]), float(info["format"]["duration"])


def has_audio(path):
    """True neu file co it nhat mot track am thanh."""
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a",
        "-show_entries", "stream=index", "-of", "csv=p=0", path,
    ])
    return bool(out.strip())


def transcode(height, with_audio):
    ladder = [r for r in LADDER if r[0] <= height] or [LADDER[0]]
    n = len(ladder)
    split = "".join(f"[s{i}]" for i in range(n))
    scales = ";".join(f"[s{i}]scale=-2:{h}[v{i}]" for i, (h, _) in enumerate(ladder))
    cmd = ["ffmpeg", "-y", "-i", SRC,
           "-filter_complex", f"[0:v]split={n}{split};{scales}"]
    for i in range(n):
        cmd += ["-map", f"[v{i}]"]
        if with_audio:
            cmd += ["-map", "0:a:0"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast",
            "-force_key_frames", "expr:gte(t,n_forced*6)"]
    if with_audio:
        cmd += ["-c:a", "aac", "-b:a", "128k"]
    for i, (_, br) in enumerate(ladder):
        cmd += [f"-b:v:{i}", br]
    if with_audio:
        var_map = " ".join(f"v:{i},a:{i},name:{h}p" for i, (h, _) in enumerate(ladder))
    else:
        var_map = " ".join(f"v:{i},name:{h}p" for i, (h, _) in enumerate(ladder))
    cmd += ["-f", "hls", "-hls_time", "6", "-hls_playlist_type", "vod",
            "-hls_flags", "independent_segments",
            "-hls_segment_filename", os.path.join(OUT, "%v", "seg_%03d.ts"),
            "-master_pl_name", "master.m3u8",
            "-var_stream_map", var_map,
            os.path.join(OUT, "%v", "index.m3u8")]
    print("Running:", " ".join(cmd), flush=True)
    subprocess.check_call(cmd)
    return [f"{h}p" for h, _ in ladder]


def upload():
    for root, _, files in os.walk(OUT):
        for name in files:
            full = os.path.join(root, name)
            key = f"{VIDEO_ID}/{os.path.relpath(full, OUT)}"
            ctype = "application/vnd.apple.mpegurl" if name.endswith(".m3u8") else "video/mp2t"
            s3.upload_file(full, HLS_BUCKET, key, ExtraArgs={"ContentType": ctype})
            print("Uploaded", key, flush=True)


def update(status, **extra):
    names = {"#s": "status", "#u": "updatedAt"}
    values = {":s": status, ":u": now()}
    sets = ["#s = :s", "#u = :u"]
    for i, (k, v) in enumerate(extra.items()):
        names[f"#k{i}"] = k
        values[f":v{i}"] = v
        sets.append(f"#k{i} = :v{i}")
    table.update_item(
        Key={"videoId": VIDEO_ID},
        UpdateExpression="SET " + ", ".join(sets),
        ExpressionAttributeNames=names,
        ExpressionAttributeValues=values,
    )


def main():
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(OUT)
    print(f"Downloading s3://{RAW_BUCKET}/{RAW_KEY}", flush=True)
    s3.download_file(RAW_BUCKET, RAW_KEY, SRC)
    height, duration = probe(SRC)
    with_audio = has_audio(SRC)
    print(f"Video cao {height}px, co am thanh: {with_audio}", flush=True)
    renditions = transcode(height, with_audio)
    upload()
    update("READY", duration=Decimal(str(round(duration, 2))),
           renditions=renditions, hlsPrefix=f"{VIDEO_ID}/")
    print("Done", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # ghi FAILED de web hien thi duoc, roi bao loi cho Batch
        print("ERROR:", e, file=sys.stderr, flush=True)
        update("FAILED", error=str(e)[:500])
        sys.exit(1)