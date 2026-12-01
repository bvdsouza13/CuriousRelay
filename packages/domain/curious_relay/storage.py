"""Opaque private objects. Authorization belongs to the caller, never the key."""

import re
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from botocore.exceptions import BotoCoreError, ClientError


class MediaStore(Protocol):
    def put(self, data: bytes, suffix: str = ".bin") -> str: ...
    def read(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...


def validate_key(key: str) -> str:
    if not re.fullmatch(r"[a-f0-9-]{36}\.[a-z0-9]{1,8}", key):
        raise ValueError("Invalid storage key.")
    return key


class LocalMediaStore:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)

    def path(self, key: str) -> Path:
        path = self.root / validate_key(key)
        if path.is_symlink() or path.resolve().parent != self.root:
            raise ValueError("Invalid storage destination.")
        return path

    def put(self, data: bytes, suffix: str = ".bin") -> str:
        key = validate_key(f"{uuid4()}{suffix}")
        with self.path(key).open("xb") as out:
            out.write(data)
        self.path(key).chmod(0o600)
        return key

    def read(self, key: str) -> bytes:
        return self.path(key).read_bytes()

    def delete(self, key: str) -> None:
        self.path(key).unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return self.path(key).is_file()

    @contextmanager
    def materialize(self, key: str):
        yield self.path(key)

    def list_older_keys(self, cutoff: datetime):
        for path in self.root.iterdir():
            if path.is_symlink() or not path.is_file():
                continue
            try:
                validate_key(path.name)
            except ValueError:
                continue
            if datetime.fromtimestamp(path.stat().st_mtime, timezone.utc) < cutoff:
                yield path.name


class S3MediaStore:
    def __init__(
        self,
        bucket: str,
        endpoint_url: str | None = None,
        prefix: str = "curious-relay/real/",
        temp_root: Path | None = None,
    ):
        import boto3

        self.bucket = bucket
        self.prefix = prefix
        self.temp_root = Path(temp_root or ".local/private-media-work")
        self.temp_root.mkdir(parents=True, mode=0o700, exist_ok=True)
        self.client = boto3.client("s3", endpoint_url=endpoint_url)

    def _call(self, method, **kwargs):
        try:
            return getattr(self.client, method)(Bucket=self.bucket, **kwargs)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in {"NoSuchKey", "404"}:
                raise FileNotFoundError("Private media is no longer available.") from None
            raise OSError("Private storage operation failed; retry or check storage permissions.") from None
        except BotoCoreError:
            raise OSError("Private storage operation failed; retry or check storage connectivity.") from None

    def put(self, data: bytes, suffix: str = ".bin") -> str:
        key = validate_key(f"{uuid4()}{suffix}")
        self._call("put_object", Key=self.prefix + key, Body=data, ServerSideEncryption="AES256")
        return key

    def read(self, key: str) -> bytes:
        try:
            return self._call("get_object", Key=self.prefix + validate_key(key))["Body"].read()
        except BotoCoreError:
            raise OSError("Private storage operation failed; retry the download.") from None

    def delete(self, key: str) -> None:
        self._call("delete_object", Key=self.prefix + validate_key(key))

    @contextmanager
    def materialize(self, key: str):
        with tempfile.TemporaryDirectory(prefix="relay-private-media-", dir=self.temp_root) as directory:
            path = Path(directory) / validate_key(key)
            path.write_bytes(self.read(key))
            path.chmod(0o600)
            yield path

    def list_older_keys(self, cutoff: datetime):
        pages = self.client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=self.prefix)
        for page in pages:
            for item in page.get("Contents", []):
                key = item["Key"][len(self.prefix) :]
                try:
                    validate_key(key)
                except ValueError:
                    continue
                if item["LastModified"] < cutoff:
                    yield key


def media_store(settings) -> MediaStore:
    if getattr(settings, "storage_backend", "local") == "s3":
        return S3MediaStore(
            settings.s3_bucket,
            settings.s3_endpoint_url,
            "curious-relay/demo/" if settings.demo else "curious-relay/real/",
            temp_root=settings.media_root / ".materialized",
        )
    return LocalMediaStore(settings.media_root)
