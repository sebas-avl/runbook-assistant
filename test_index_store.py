"""Tests for index_store with a fake S3 in memory: no AWS calls, no cost."""

import hashlib

import pytest
from botocore.exceptions import ClientError

from index_store import get_index, upload_index
from vector_store import build_index

CHUNKS = [{"text": "a", "source": "x.md"}, {"text": "b", "source": "y.md"}]
VECTORS = [[1.0, 0.0], [0.0, 1.0]]


class FakeBody:
    def __init__(self, data):
        self.data = data

    def read(self):
        return self.data


class FakeS3:
    """Keeps objects in a dict instead of calling AWS, and counts downloads."""

    def __init__(self):
        self.objects = {}
        self.downloads = 0

    def put_object(self, Bucket, Key, Body):
        self.objects[Key] = Body

    def head_object(self, Bucket, Key):
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return {"ETag": hashlib.md5(self.objects[Key]).hexdigest()}

    def get_object(self, Bucket, Key):
        self.downloads += 1
        return {"Body": FakeBody(self.objects[Key])}


# Every test gets a new fake S3 and an empty cache, so tests don't affect each other
@pytest.fixture
def fake_s3(monkeypatch):
    s3 = FakeS3()
    monkeypatch.setattr("index_store.get_client", lambda: s3)
    monkeypatch.setattr("index_store._cache", {"etag": None, "index": None, "chunks": None})
    return s3


def test_upload_then_get_index_returns_the_same_index(fake_s3):
    upload_index(build_index(VECTORS), CHUNKS, "bucket")
    index, chunks = get_index("bucket")
    assert index.ntotal == 2
    assert chunks == CHUNKS


def test_get_index_uses_the_cache_while_the_etag_is_the_same(fake_s3):
    upload_index(build_index(VECTORS), CHUNKS, "bucket")
    get_index("bucket")
    get_index("bucket")
    assert fake_s3.downloads == 2  # one download of the 2 objects, not two


def test_get_index_downloads_again_when_the_etag_changes(fake_s3):
    upload_index(build_index(VECTORS), CHUNKS, "bucket")
    get_index("bucket")
    new_chunks = [{"text": "c", "source": "z.md"}, {"text": "d", "source": "w.md"}]
    upload_index(build_index(VECTORS), new_chunks, "bucket")
    _, chunks = get_index("bucket")
    assert chunks == new_chunks
    assert fake_s3.downloads == 4


def test_get_index_without_index_raises_file_not_found(fake_s3):
    with pytest.raises(FileNotFoundError):
        get_index("bucket")