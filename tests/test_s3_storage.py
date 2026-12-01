"""S3 SDK protocol contracts; these do not claim a hosted bucket was exercised."""

from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from botocore.response import StreamingBody
from botocore.stub import ANY, Stubber
from curious_relay.storage import S3MediaStore


@pytest.fixture
def store(monkeypatch, tmp_path):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "synthetic-test-only")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic-test-only")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    return S3MediaStore("private-fixture", "http://127.0.0.1:9", "curious-relay/demo/", tmp_path)


def test_sdk_private_upload_download_materialization_and_delete(store):
    raw = b"Synthetic private media fixture"
    with Stubber(store.client) as stub:
        stub.add_response(
            "put_object",
            {},
            {"Bucket": store.bucket, "Key": ANY, "Body": raw, "ServerSideEncryption": "AES256"},
        )
        key = store.put(raw, ".wav")
        assert key.endswith(".wav") and "/" not in key
        stub.add_response(
            "get_object",
            {"Body": StreamingBody(BytesIO(raw), len(raw))},
            {"Bucket": store.bucket, "Key": store.prefix + key},
        )
        with store.materialize(key) as path:
            assert path.read_bytes() == raw
            assert path.stat().st_mode & 0o777 == 0o600
        assert not path.exists()
        stub.add_response("delete_object", {}, {"Bucket": store.bucket, "Key": store.prefix + key})
        store.delete(key)
        stub.assert_no_pending_responses()


def test_s3_expiration_listing_is_prefix_scoped_and_ignores_unknown_keys(store):
    key = "00000000-0000-0000-0000-000000000001.wav"
    cutoff = datetime.now(timezone.utc)
    with Stubber(store.client) as stub:
        stub.add_response(
            "list_objects_v2",
            {
                "Contents": [
                    {"Key": store.prefix + key, "LastModified": cutoff - timedelta(days=1)},
                    {
                        "Key": store.prefix + "unknown-private-name.txt",
                        "LastModified": cutoff - timedelta(days=1),
                    },
                    {
                        "Key": store.prefix + "00000000-0000-0000-0000-000000000002.wav",
                        "LastModified": cutoff + timedelta(days=1),
                    },
                ]
            },
            {"Bucket": store.bucket, "Prefix": store.prefix},
        )
        assert list(store.list_older_keys(cutoff)) == [key]
        stub.assert_no_pending_responses()


def test_s3_missing_and_denied_objects_do_not_reveal_provider_details(store):
    key = "00000000-0000-0000-0000-000000000001.wav"
    with Stubber(store.client) as stub:
        stub.add_client_error("get_object", "NoSuchKey", "private-key-detail", 404)
        with pytest.raises(FileNotFoundError, match="no longer available"):
            store.read(key)
        stub.add_client_error("put_object", "AccessDenied", "private-bucket-policy", 403)
        with pytest.raises(OSError, match="Private storage operation failed"):
            store.put(b"synthetic")
        stub.assert_no_pending_responses()
    with pytest.raises(ValueError):
        store.read("../another-household/object")
