import asyncio
import logging
import os
import socket
from typing import Optional
import boto3
from botocore.exceptions import ClientError
from botocore.config import Config
from app.config import settings

logger = logging.getLogger(__name__)


def get_local_ip() -> str:
    """Dynamically get the host's local Wi-Fi / ethernet IP address."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # Doesn't need to connect, just needs to route
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "localhost"


class S3Storage:
    """Thread-safe S3/MinIO client wrapper for async environments with local filesystem fallback."""

    def __init__(self):
        self.bucket_name = settings.S3_BUCKET_NAME
        self.endpoint_url = settings.S3_ENDPOINT_URL
        self.access_key = settings.S3_ACCESS_KEY
        self.secret_key = settings.S3_SECRET_KEY
        self.region = settings.S3_REGION

        # Initialize boto3 client with reasonable timeouts for video uploads (up to 50MB)
        config = Config(
            connect_timeout=30,
            read_timeout=120,
            retries={"max_attempts": 1},
            max_pool_connections=10,
        )
        self.client = boto3.client(
            "s3",
            endpoint_url=self.endpoint_url,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            region_name=self.region,
            config=config,
        )

    def _upload_file_sync(self, file_data: bytes, object_name: str, content_type: str) -> bool:
        """Synchronous file upload with local fallback."""
        try:
            self.client.put_object(
                Bucket=self.bucket_name,
                Key=object_name,
                Body=file_data,
                ContentType=content_type,
            )
            logger.info(f"Successfully uploaded {object_name} to S3.")
            return True
        except Exception as e:
            logger.warning(
                f"Failed to upload {object_name} to S3 ({e}). Falling back to local filesystem storage."
            )
            try:
                # Save locally under uploads/
                local_path = os.path.join("uploads", object_name)
                os.makedirs(os.path.dirname(local_path), exist_ok=True)
                with open(local_path, "wb") as f:
                    f.write(file_data)
                logger.info(f"Successfully saved {object_name} locally at {local_path}.")
                return True
            except Exception as local_err:
                logger.error(f"Local storage fallback failed: {local_err}")
                return False

    def _delete_file_sync(self, object_name: str) -> bool:
        """Synchronous file deletion from both S3 and local storage."""
        s3_success = False
        try:
            self.client.delete_object(
                Bucket=self.bucket_name,
                Key=object_name,
            )
            s3_success = True
            logger.info(f"Deleted {object_name} from S3.")
        except Exception as e:
            logger.warning(f"Failed to delete {object_name} from S3: {e}")

        # Try to delete from local uploads too
        try:
            local_path = os.path.join("uploads", object_name)
            if os.path.exists(local_path):
                os.remove(local_path)
                logger.info(f"Deleted local file {local_path}.")
                return True
        except Exception as local_err:
            logger.error(f"Failed to delete local file {object_name}: {local_err}")

        return s3_success

    async def upload_file(self, file_data: bytes, object_name: str, content_type: str) -> Optional[str]:
        """Upload file asynchronously using thread pool.

        Returns public URL of the uploaded object or None if failed.
        """
        success = await asyncio.to_thread(
            self._upload_file_sync, file_data, object_name, content_type
        )
        if success:
            # Check if the file exists locally to determine URL scheme
            local_path = os.path.join("uploads", object_name)
            if os.path.exists(local_path):
                # Dynamically construct local IP base URL so mobile devices on the network can reach it
                local_ip = get_local_ip()
                return f"http://{local_ip}:8000/uploads/{object_name}"
            
            # For S3, dynamically replace localhost with local IP so mobile devices can reach it
            cdn_url = settings.CDN_BASE_URL
            if "localhost" in cdn_url:
                local_ip = get_local_ip()
                cdn_url = cdn_url.replace("localhost", local_ip)
            return f"{cdn_url}/{object_name}"
        return None

    async def delete_file(self, object_name: str) -> bool:
        """Delete file from S3 / local storage asynchronously."""
        if object_name.startswith("http://") or object_name.startswith("https://"):
            # Strip base URL to get the object key
            if "/uploads/" in object_name:
                object_name = object_name.split("/uploads/")[-1]
            elif settings.CDN_BASE_URL in object_name:
                object_name = object_name.replace(f"{settings.CDN_BASE_URL}/", "")
            elif self.endpoint_url in object_name:
                object_name = object_name.replace(f"{self.endpoint_url}/{self.bucket_name}/", "")
            else:
                # Fallback extraction from URL path
                parts = object_name.split("/")
                if len(parts) > 3:
                    object_name = "/".join(parts[3:])

        return await asyncio.to_thread(self._delete_file_sync, object_name)


# Global instance
storage = S3Storage()

