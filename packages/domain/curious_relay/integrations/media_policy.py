"""Evidence eligibility, separate from provider caption visibility and written lesson availability."""


def media_eligibility(
    record: dict, *, exact_required=False, require_transcript=False, independent_check=False
):
    reasons = []
    if record.get("review_status") != "approved":
        reasons.append("unreviewed")
    if exact_required and record.get("match_type") != "exact":
        reasons.append("related_not_exact")
    if require_transcript:
        if record.get("transcript_status") != "approved":
            reasons.append("transcript_unavailable")
        if not record.get("alignment_verified"):
            reasons.append("alignment_unverified")
        if not record.get("media_version") or record.get("media_version") != record.get(
            "transcript_media_version"
        ):
            reasons.append("media_version_mismatch")
    if independent_check and record.get("answer_revealing"):
        reasons.append("answer_revealing")
    return reasons
