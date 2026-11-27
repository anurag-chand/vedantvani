#!/usr/bin/env python3
"""
Upload Valmiki Ramayana audio files to Cloudflare R2 bucket.
Supports multi-threaded parallel uploads via S3-compatible API (boto3) or rclone.
"""

import os
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

AUDIO_DIR = Path(__file__).resolve().parent.parent / "data" / "valmiki-ramayana" / "audio"

def upload_via_boto3(account_id, access_key, secret_key, bucket_name, prefix="valmiki-ramayana/audio"):
    try:
        import boto3
        from botocore.config import Config
    except ImportError:
        print("boto3 is not installed. Installing boto3...")
        os.system("pip install boto3")
        import boto3
        from botocore.config import Config

    endpoint_url = f"https://{account_id}.r2.cloudflarestorage.com"
    s3 = boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(signature_version="s3v4", max_pool_connections=50),
        region_name="auto"
    )

    files = list(AUDIO_DIR.glob("*.m4a"))
    total = len(files)
    print(f"Found {total} audio files to upload to R2 bucket '{bucket_name}'...")

    def upload_file(f):
        key = f"{prefix}/{f.name}" if prefix else f.name
        try:
            s3.upload_file(
                str(f),
                bucket_name,
                key,
                ExtraArgs={"ContentType": "audio/mp4", "CacheControl": "public, max-age=31536000"}
            )
            return True, f.name
        except Exception as e:
            return False, f"{f.name}: {e}"

    completed = 0
    errors = 0
    with ThreadPoolExecutor(max_workers=32) as executor:
        futures = {executor.submit(upload_file, f): f for f in files}
        for future in as_completed(futures):
            success, name = future.result()
            completed += 1
            if not success:
                errors += 1
                print(f"[ERROR] {name}")
            if completed % 1000 == 0 or completed == total:
                print(f"Progress: {completed}/{total} ({(completed/total)*100:.1f}%) | Errors: {errors}")

    print(f"\nUpload complete! {completed - errors}/{total} files uploaded successfully.")

if __name__ == "__main__":
    if len(sys.argv) < 5:
        print("Usage: python3 upload_audio_to_r2.py <ACCOUNT_ID> <ACCESS_KEY_ID> <SECRET_ACCESS_KEY> <BUCKET_NAME> [PREFIX]")
        print("\nOr set environment variables:")
        print("  CLOUDFLARE_ACCOUNT_ID")
        print("  R2_ACCESS_KEY_ID")
        print("  R2_SECRET_ACCESS_KEY")
        print("  R2_BUCKET_NAME")
        account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
        access_key = os.environ.get("R2_ACCESS_KEY_ID")
        secret_key = os.environ.get("R2_SECRET_ACCESS_KEY")
        bucket_name = os.environ.get("R2_BUCKET_NAME")
        prefix = os.environ.get("R2_PREFIX", "valmiki-ramayana/audio")
        if not (account_id and access_key and secret_key and bucket_name):
            sys.exit(1)
    else:
        account_id = sys.argv[1]
        access_key = sys.argv[2]
        secret_key = sys.argv[3]
        bucket_name = sys.argv[4]
        prefix = sys.argv[5] if len(sys.argv) > 5 else "valmiki-ramayana/audio"

    upload_via_boto3(account_id, access_key, secret_key, bucket_name, prefix)
