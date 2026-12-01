from decimal import Decimal

import pytest
from curious_relay.captions import parse_captions
from curious_relay.finance import preview_csv, project_savings
from curious_relay.storage import LocalMediaStore


def test_timed_caption_boundaries_and_silence():
    cues = parse_captions(
        b"1\n00:00:01,200 --> 00:00:03,000\nPass with your left foot.\n\n"
        b"2\n00:00:06,000 --> 00:00:08,000\nStop.\n",
        "srt",
        9000,
    )
    assert [(c.start_ms, c.end_ms) for c in cues] == [(1200, 3000), (6000, 8000)]
    assert cues[0].text == "Pass with your left foot."
    assert cues[0].id != cues[1].id


@pytest.mark.parametrize(
    "text",
    [
        "1\n00:00:02,000 --> 00:00:01,000\nWrong\n",
        "1\n00:00:01,000 --> 00:00:30,000\nWrong\n",
        "not captions",
    ],
)
def test_malformed_captions_rejected(text):
    with pytest.raises(ValueError):
        parse_captions(text.encode(), "srt", 5000)


def test_untimed_text_never_fabricates_cues():
    assert parse_captions(b"Pass the ball.", "txt", 5000) == []


def test_private_storage_blocks_traversal_and_supports_delete(tmp_path):
    store = LocalMediaStore(tmp_path)
    key = store.put(b"private", suffix=".bin")
    assert store.read(key) == b"private"
    with pytest.raises(ValueError):
        store.read("../elsewhere")
    store.delete(key)
    assert not store.exists(key)


def test_import_reports_every_row_and_does_not_infer_holdings():
    result = preview_csv(
        b"date,type,symbol,quantity,amount,currency\n2026-01-01,buy,ABC,2,10.10,USD\n2026-01-01,buy,ABC,2,10.10,USD\nwrong,fee,,,bad,USD\n2026-01-02,mystery,,,1,USD\n"
    )
    assert [r["status"] for r in result["rows"]] == ["valid", "duplicate", "invalid", "unsupported"]
    assert result["current_holdings"] is None
    assert result["performance"] is None


def test_projection_zero_rate_exact_and_currency_required():
    result = project_savings("100", "10", 2, "0", "0", "USD")
    assert Decimal(result["nominal_balance"]) == Decimal("340.00")
    assert result["assumptions"]["contribution_timing"] == "end_of_month"
    with pytest.raises(ValueError):
        project_savings("100", "10", 2, "0", "0", "")


def test_extra_csv_columns_are_reported_as_invalid_rows():
    result = preview_csv(b"date,type,symbol,quantity,amount,currency\n2026-01-01,buy,ABC,2,10,USD,extra\n")
    assert result["rows"][0]["status"] == "invalid"


def test_incomplete_imports_and_currency_precision_are_explicit():
    rows = preview_csv(b"date,type,symbol,quantity,amount,currency\n2026-01-01,deposit,,,,USD\n")["rows"]
    assert rows[0]["status"] == "incomplete"
    assert project_savings("100", "1", 1, "0", "0", "JPY")["nominal_balance"] == "112"
    with pytest.raises(ValueError):
        project_savings("100.01", "1", 1, "0", "0", "JPY")


def test_object_storage_failure_is_normalized_for_retryable_cleanup():
    from botocore.exceptions import ClientError
    from curious_relay.storage import S3MediaStore

    class FailedClient:
        def delete_object(self, **kwargs):
            raise ClientError(
                {"Error": {"Code": "AccessDenied", "Message": "private provider details"}}, "DeleteObject"
            )

    store = object.__new__(S3MediaStore)
    store.bucket = "private-bucket"
    store.prefix = "curious-relay/demo/"
    store.client = FailedClient()
    with pytest.raises(OSError, match="Private storage operation failed"):
        store.delete("00000000-0000-0000-0000-000000000000.bin")
