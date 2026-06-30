import boto3
import json

client = boto3.client(
    "s3",
    endpoint_url="http://minio:9000",
    aws_access_key_id="minioadmin",
    aws_secret_access_key="minioadmin",
    region_name="us-east-1"
)

bucket_name = "gloubex-media"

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

# Set public policy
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
