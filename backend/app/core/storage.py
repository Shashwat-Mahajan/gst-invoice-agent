"""
Thin wrapper around the MinIO client. Every uploaded invoice/PO/bank-CSV
file goes through here — nothing else in the app should import `minio`
directly, so the storage backend stays swappable later if needed.
"""

from io import BytesIO

from minio import Minio
from minio.error import S3Error

from app.core.config import settings

_client: Minio | None = None


def get_minio_client() -> Minio:
    global _client
    if _client is None:
        _client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
    return _client


def ensure_bucket_exists(bucket: str = settings.storage_bucket) -> None:
    client = get_minio_client()
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)


def upload_file(
    object_name: str,
    data: bytes,
    content_type: str,
    bucket: str = settings.storage_bucket,
) -> str:
    """
    Uploads raw bytes to MinIO under object_name (e.g. '{org_id}/invoices/{uuid}.pdf').
    Returns the object_name — callers store this in the DB, not a full URL,
    since presigned URLs are generated on demand and expire.
    """
    client = get_minio_client()
    ensure_bucket_exists(bucket)
    client.put_object(
        bucket,
        object_name,
        data=BytesIO(data),
        length=len(data),
        content_type=content_type,
    )
    return object_name


def get_presigned_url(
    object_name: str, bucket: str = settings.storage_bucket, expires_seconds: int = 3600
) -> str:
    from datetime import timedelta

    client = get_minio_client()
    return client.presigned_get_object(
        bucket, object_name, expires=timedelta(seconds=expires_seconds)
    )


def download_file(object_name: str, bucket: str = settings.storage_bucket) -> bytes:
    client = get_minio_client()
    response = client.get_object(bucket, object_name)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()
