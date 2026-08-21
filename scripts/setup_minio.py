"""Create the media bucket and give it a public read-only policy.

The backend does this on startup too (app/main.py lifespan). Run this manually
when bootstrapping a fresh MinIO instance or after wiping the volume.

    python scripts/setup_minio.py

Credentials come from .env (S3_* keys) — never hardcode them here.
"""

import json
import os
import sys

# scripts/ lives one level below the project root, which is where `app` is.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import boto3

from app.config import settings

client = boto3.client(
    "s3",
    endpoint_url=settings.S3_ENDPOINT_URL,
    aws_access_key_id=settings.S3_ACCESS_KEY,
    aws_secret_access_key=settings.S3_SECRET_KEY,
    region_name=settings.S3_REGION,
)

bucket_name = settings.S3_BUCKET_NAME
print(f"Endpoint: {settings.S3_ENDPOINT_URL}")
print(f"Bucket:   {bucket_name}")

# Create bucket if it doesn't exist
try:
    client.create_bucket(Bucket=bucket_name)
    print(f"Bucket '{bucket_name}' created successfully.")
except Exception as e:
    # Check if already exists
    if "BucketAlreadyOwnedByYou" in str(e) or "BucketAlreadyExists" in str(e):
        print(f"Bucket '{bucket_name}' already exists.")
    else:
        print(f"Failed to create bucket: {e}")

# Set public policy. Objects are readable by anyone, but only through nginx —
# MinIO itself is bound to 127.0.0.1 (see docker-compose.yml).
policy = {
    "Version": "2012-10-17",
    "Statement": [
        {
            "Sid": "PublicReadGetObject",
            "Effect": "Allow",
            "Principal": "*",
            "Action": ["s3:GetObject"],
            "Resource": [f"arn:aws:s3:::{bucket_name}/*"]
        }
    ]
}

try:
    policy_str = json.dumps(policy)
    client.put_bucket_policy(Bucket=bucket_name, Policy=policy_str)
    print(f"Successfully set public read-only policy for bucket '{bucket_name}'.")
except Exception as e:
    print(f"Failed to set bucket policy: {e}")
