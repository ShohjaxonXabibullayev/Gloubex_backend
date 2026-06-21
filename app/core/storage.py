import asyncio
import logging
from typing import Optional
import boto3
from botocore.exceptions import ClientError
from app.config import settings

logger = logging.getLogger(__name__)

class S3Storage:
    """Thread-safe S3/MinIO client wrapper for async environments."""

    def __init__(self):
        self.bucket_name = settings.S3_BUCKET_NAME
        self.endpoint_url = settings.S3_ENDPOINT_URL
        self.access_key = settings.S3_ACCESS_KEY
        self.secret_key = settings.S3_SECRET_KEY
        self.region = settings.S3_REGION

        # Initialize boto3 client
        self.client = boto3.client(
            "s3",
            endpoint_url=self.endpoint_url,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            region_name=self.region,
        )

    def _upload_file_sync(self, file_data: bytes, object_name: str, content_type: str) -> bool:
        """Synchronous file upload."""
        try:
            self.client.put_object(
                Bucket=self.bucket_name,
                Key=object_name,
                Body=file_data,
                ContentType=content_type,
            )
            return True
        except ClientError as e:
            logger.error(f"Failed to upload {object_name} to S3: {e}")
            return False

    def _delete_file_sync(self, object_name: str) -> bool:
        """Synchronous file deletion."""
        try:
            self.client.delete_object(
                Bucket=self.bucket_name,
                Key=object_name,
            )
            return True
        except ClientError as e:
            logger.error(f"Failed to delete {object_name} from S3: {e}")
            return False

    async def upload_file(self, file_data: bytes, object_name: str, content_type: str) -> Optional[str]:
        """Upload file asynchronously using thread pool.

        Returns public URL of the uploaded object or None if failed.
        """
        success = await asyncio.to_thread(
            self._upload_file_sync, file_data, object_name, content_type
        )
        if success:
            return f"{settings.CDN_BASE_URL}/{object_name}"
        return None

    async def delete_file(self, object_name: str) -> bool:
        """Delete file from S3 asynchronously."""
        if object_name.startswith(settings.CDN_BASE_URL):
            object_name = object_name.replace(f"{settings.CDN_BASE_URL}/", "")
        elif object_name.startswith(self.endpoint_url):
            object_name = object_name.replace(f"{self.endpoint_url}/{self.bucket_name}/", "")

        return await asyncio.to_thread(self._delete_file_sync, object_name)


# Global instance
storage = S3Storage()
