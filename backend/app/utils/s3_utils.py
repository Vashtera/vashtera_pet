"""Photo storage in AWS S3: object keys, public URLs, upload and delete."""

import asyncio
import logging
import threading
from collections.abc import Iterable
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from core.config import settings

logger = logging.getLogger(__name__)

PREMISE_PHOTOS = "premise_photos"
PROFILE_PICS = "profile_pics"


class StorageError(Exception):
    """The object could not be saved in S3."""


def public_url(prefix: str, file_name: str) -> str:
    """Return the public address of an object. Both prefixes allow public reads."""
    host = f"{settings.s3_bucket_name}.s3.{settings.s3_region}.amazonaws.com"
    return f"https://{host}/{prefix}/{file_name}"


class S3Storage:
    """Thin async wrapper over the blocking boto3 client.

    The backend's IAM user may only put and delete objects, so nothing here
    lists or reads the bucket.
    """

    def __init__(self) -> None:
        """Do nothing yet: the client is created on first use."""
        self._client: Any = None
        self._lock = threading.Lock()

    def _get_client(self) -> Any:
        """Create the client once. It is thread-safe and shared by all calls."""
        with self._lock:
            if self._client is None:
                key_id = settings.s3_access_key_id
                secret = settings.s3_secret_access_key
                self._client = boto3.session.Session().client(
                    "s3",
                    region_name=settings.s3_region,
                    endpoint_url=settings.s3_endpoint_url,
                    aws_access_key_id=key_id.get_secret_value() if key_id else None,
                    aws_secret_access_key=secret.get_secret_value() if secret else None,
                    config=Config(
                        connect_timeout=5,
                        read_timeout=15,
                        retries={"total_max_attempts": 3, "mode": "standard"},
                    ),
                )
            return self._client

    def _put(self, key: str, data: bytes, content_type: str) -> None:
        self._get_client().put_object(
            Bucket=settings.s3_bucket_name,
            Key=key,
            Body=data,
            ContentType=content_type,
            # File names are never reused, so browsers may keep the file.
            CacheControl="public, max-age=31536000, immutable",
        )

    def _delete(self, key: str) -> None:
        self._get_client().delete_object(Bucket=settings.s3_bucket_name, Key=key)

    async def put(
        self, prefix: str, file_name: str, data: bytes, content_type: str
    ) -> None:
        """Upload an object in a worker thread.

        Raises:
            StorageError: If S3 rejected the upload or did not answer.
        """
        key = f"{prefix}/{file_name}"
        try:
            await asyncio.to_thread(self._put, key, data, content_type)
        except (BotoCoreError, ClientError) as error:
            logger.error("S3 upload failed: key=%s, error=%s", key, _reason(error))
            raise StorageError from error

    async def delete(self, prefix: str, file_names: Iterable[str]) -> None:
        """Delete objects that the database does not reference any more.

        Never raises: the database change is already saved. A failure leaves
        an orphan object, so its key is logged for a manual cleanup.
        """
        for file_name in file_names:
            key = f"{prefix}/{file_name}"
            try:
                await asyncio.to_thread(self._delete, key)
            except (BotoCoreError, ClientError) as error:
                logger.error("S3 orphan left: key=%s, error=%s", key, _reason(error))


def _reason(error: Exception) -> str:
    """Short error name for the log, without request details."""
    if isinstance(error, ClientError):
        return error.response.get("Error", {}).get("Code", "ClientError")
    return type(error).__name__


storage = S3Storage()


def get_storage() -> S3Storage:
    """FastAPI dependency returning the shared storage."""
    return storage
