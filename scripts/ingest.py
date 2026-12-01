"""Explicitly index one approved canonical content version through configured external adapters."""

import argparse
import json
from uuid import UUID

from curious_relay.config import Settings
from curious_relay.integrations.config import IntegrationSettings
from curious_relay.integrations.runtime import index_content_version
from curious_relay.integrations.types import IntegrationError


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--content-version", required=True, type=UUID, help="Canonical ContentVersion row UUID"
    )
    parser.add_argument(
        "--allow-external",
        action="store_true",
        help="Authorize this external request; approved grants and server enablement remain required",
    )
    parser.add_argument(
        "--destination", default="primary", help="Server-configured embedding destination name"
    )
    args = parser.parse_args()
    if not args.allow_external:
        parser.error("--allow-external is required; no database lookup or provider call was performed")
    try:
        settings, integrations = Settings(), IntegrationSettings()
        if not integrations.availability()["configured"]:
            parser.exit(
                2, "Catalog indexing is disabled or missing server configuration; no provider call ran.\n"
            )
        status = index_content_version(
            settings,
            str(args.content_version),
            integration_settings=integrations,
            destination=args.destination,
        )
    except (IntegrationError, ValueError):
        parser.exit(
            2, "Indexing did not finish. Check canonical approval, publication grants and configuration.\n"
        )
    except Exception:
        parser.exit(
            2,
            "Indexing failed; provider responses, private content and connection details were not logged.\n",
        )
    print(json.dumps({"content_version_id": str(args.content_version), "indexing_status": status}))
    return 0 if status == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
