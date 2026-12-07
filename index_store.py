"""Save and load the RAG index in S3, so every ECS task uses the same one."""

import json
import os
from functools import cache

import boto3
import faiss
import numpy as np
from botocore.exceptions import ClientError

INDEX_KEY = "index/index.faiss"
METADATA_KEY = "index/metadata.json"

# Last index downloaded from S3, reused while its ETag does not change
_cache = {"etag": None, "index": None, "chunks": None}


@cache
def get_client():
    return boto3.client("s3", region_name=os.environ["AWS_REGION"])

def upload_index(index: faiss.IndexFlatIP, chunks: list[dict[str, str]], bucket: str) -> None:
    index_bytes = faiss.serialize_index(index).tobytes()
    metadata_bytes = json.dumps(chunks).encode("utf-8")
    # Metadata goes last: when its ETag changes, the new index is already there
    get_client().put_object(Bucket=bucket, Key=INDEX_KEY, Body=index_bytes)
    get_client().put_object(Bucket=bucket, Key=METADATA_KEY, Body=metadata_bytes)

def get_index(bucket: str) -> tuple[faiss.IndexFlatIP, list[dict[str, str]]]:
    try:
        etag = get_client().head_object(Bucket=bucket, Key=METADATA_KEY)["ETag"]
    except ClientError as error:
        if error.response["Error"]["Code"] in ("404", "NoSuchKey"):
            raise FileNotFoundError(f"No index found in bucket {bucket}") from error
        raise
    if etag != _cache["etag"]:
        index_bytes = get_client().get_object(Bucket=bucket, Key=INDEX_KEY)["Body"].read()
        metadata_bytes = get_client().get_object(Bucket=bucket, Key=METADATA_KEY)["Body"].read()
        _cache["index"] = faiss.deserialize_index(np.frombuffer(index_bytes, dtype="uint8"))
        _cache["chunks"] = json.loads(metadata_bytes)
        _cache["etag"] = etag
    return _cache["index"], _cache["chunks"]