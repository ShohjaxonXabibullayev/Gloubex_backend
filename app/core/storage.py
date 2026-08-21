import asyncio
import logging
import os
import socket
from typing import Optional
from urllib.parse import urlparse
import boto3
from botocore.exceptions import ClientError
from botocore.config import Config
from app.config import settings

logger = logging.getLogger(__name__)


def get_local_ip() -> str:
    """Dynamically get the host's local Wi-Fi / ethernet IP address.

    Only meaningful for local development, where a phone on the same network
    needs a reachable address instead of `localhost`. Never use this to build
    URLs that get stored in the database on a real server — there it returns
    the server's own IP, which produces plain-HTTP URLs pointing at ports that
    should not be public.
    """
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # Doesn't need to connect, just needs to route
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "localhost"


def _dev_reachable(base_url: str) -> str:
    """In DEBUG only, swap `localhost` for the LAN IP so a phone can reach it."""
    if settings.DEBUG and "localhost" in base_url:
        return base_url.replace("localhost", get_local_ip())
    return base_url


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

    def _upload_file_sync(self, file_data: bytes, object_name: str, content_type: str) -> Optional[str]:
        """Synchronous file upload with local fallback.

        Returns "s3" or "local" to say which backend actually stored the file,
        or None if both failed. The caller needs to know which one it was —
        checking whether the local path exists afterwards is unreliable, since
        a previous fallback may have left a file with the same key behind.
        """
        try:
            self.client.put_object(
                Bucket=self.bucket_name,
                Key=object_name,
                Body=file_data,
                ContentType=content_type,
            )
            logger.info(f"Successfully uploaded {object_name} to S3.")
            return "s3"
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
                return "local"
            except Exception as local_err:
                logger.error(f"Local storage fallback failed: {local_err}")
                return None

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
        backend = await asyncio.to_thread(
            self._upload_file_sync, file_data, object_name, content_type
        )
        if backend == "s3":
            return f"{_dev_reachable(settings.CDN_BASE_URL)}/{object_name}"
        if backend == "local":
            return f"{_dev_reachable(settings.PUBLIC_BASE_URL)}/uploads/{object_name}"
        return None

    async def delete_file(self, object_name: str) -> bool:
        """Delete file from S3 / local storage asynchronously.

        Accepts either a bare object key or any of the public URL shapes the
        database has held over time (CDN, direct MinIO endpoint, /uploads,
        and the old `http://<server-ip>:9000/...` form).
        """
        if object_name.startswith("http://") or object_name.startswith("https://"):
            path = urlparse(object_name).path.lstrip("/")
            # /uploads/<key> — the local-filesystem fallback
            if "uploads/" in path:
                object_name = path.split("uploads/", 1)[-1]
            else:
                # Everything else is bucket-relative; drop a leading bucket
                # segment if the URL carries one (CDN and direct-MinIO URLs do,
                # a bucket-scoped virtual host does not).
                if path.startswith(f"{self.bucket_name}/"):
                    path = path[len(self.bucket_name) + 1:]
                object_name = path

        return await asyncio.to_thread(self._delete_file_sync, object_name)


# Global instance
storage = S3Storage()

