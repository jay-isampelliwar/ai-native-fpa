"""Saving uploaded files to S3 when a bucket is set, else under the upload folder, one folder per user."""

import asyncio
from functools import lru_cache
from pathlib import Path
from typing import Any
from uuid import uuid4

import boto3

from app.core.config import get_settings


def upload_root() -> Path:

    """The folder every uploaded file lives under when no bucket is set."""

    return Path(get_settings().UPLOAD_DIR)


@lru_cache
def s3_client() -> Any:

    """One S3 client for the process, signed in by the machine's IAM role."""

    return boto3.client("s3", region_name=get_settings().S3_REGION)


def put_object(
    bucket: str,
    key: str,
    data: bytes
    ) -> None:

    """Upload the bytes to the bucket under the key."""

    s3_client().put_object(Bucket=bucket, Key=key, Body=data)


def get_object(
    bucket: str,
    key: str
    ) -> bytes:

    """Download the bytes saved in the bucket under the key."""

    return s3_client().get_object(Bucket=bucket, Key=key)["Body"].read()


def delete_object(
    bucket: str,
    key: str
    ) -> None:

    """Remove the object saved in the bucket under the key; a key that is already gone is not an error."""

    s3_client().delete_object(Bucket=bucket, Key=key)


async def save_file(
    user_id: int,
    ending: str,
    data: bytes
    ) -> str:

    """Save the file under the user's folder with a random name, and return its relative path."""

    relative = f"{user_id}/{uuid4().hex}{ending}"
    bucket = get_settings().S3_BUCKET

    if bucket:

        await asyncio.to_thread(put_object, bucket, relative, data)

        return relative

    target = upload_root() / relative

    await asyncio.to_thread(target.parent.mkdir, parents=True, exist_ok=True)
    await asyncio.to_thread(target.write_bytes, data)

    return relative


async def load_file(relative: str) -> bytes:

    """Read a saved file back by its relative path."""

    bucket = get_settings().S3_BUCKET

    if bucket:
        return await asyncio.to_thread(get_object, bucket, relative)

    return await asyncio.to_thread((upload_root() / relative).read_bytes)


async def delete_file(relative: str) -> None:

    """Remove a saved file by its relative path, from the bucket when one is set, else from the upload folder."""

    bucket = get_settings().S3_BUCKET

    if bucket:

        await asyncio.to_thread(delete_object, bucket, relative)

        return

    await asyncio.to_thread((upload_root() / relative).unlink, missing_ok=True)
