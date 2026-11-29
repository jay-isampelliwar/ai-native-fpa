"""Tests for saving uploads to the local folder or to S3, with the S3 client faked."""

import io
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.features.documents import storage


class FakeS3:

    """Keeps uploaded objects in a dict, the way S3 keeps them in a bucket."""

    def __init__(self) -> None:

        """Start with an empty store."""

        self.objects: dict[tuple[str, str], bytes] = {}

    def put_object(
        self,
        Bucket: str,
        Key: str,
        Body: bytes
        ) -> None:

        """Store the bytes under the bucket and key."""

        self.objects[(Bucket, Key)] = Body

    def get_object(
        self,
        Bucket: str,
        Key: str
        ) -> dict[str, io.BytesIO]:

        """Return the stored bytes in the shape boto3 gives back."""

        return {"Body": io.BytesIO(self.objects[(Bucket, Key)])}


@pytest.fixture
def fake_s3(monkeypatch: pytest.MonkeyPatch) -> FakeS3:

    """Point storage at a fake bucket and a fake client."""

    client = FakeS3()

    monkeypatch.setattr(get_settings(), "S3_BUCKET", "finmate-uploads")
    monkeypatch.setattr(storage, "s3_client", lambda: client)

    return client


async def test_local_save_and_load(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path
    ) -> None:

    """Without a bucket the file is written under the upload folder and read back."""

    monkeypatch.setattr(get_settings(), "S3_BUCKET", None)
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))

    relative = await storage.save_file(7, ".pdf", b"statement")

    assert relative.startswith("7/")
    assert relative.endswith(".pdf")
    assert (tmp_path / relative).read_bytes() == b"statement"
    assert await storage.load_file(relative) == b"statement"


async def test_s3_save_and_load(
    fake_s3: FakeS3,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch
    ) -> None:

    """With a bucket the file goes to S3 under the user's folder and nothing is written to disk."""

    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))

    relative = await storage.save_file(7, ".xlsx", b"workbook")

    assert relative.startswith("7/")
    assert fake_s3.objects[("finmate-uploads", relative)] == b"workbook"
    assert list(tmp_path.iterdir()) == []
    assert await storage.load_file(relative) == b"workbook"
