"""Fail on every Python advisory except one documented, expiring Pillow mitigation.

The raw pip-audit JSON is always retained as CI evidence. This gate neither hides
the advisory nor labels a dependency set as vulnerability-free.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

KNOWN_ID = "GHSA-rr9w-vmjp-9cg9"
KNOWN_ALIAS = "CVE-2026-137940"
REVIEW_BEFORE = "2027-01-28"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    data = json.loads(args.report.read_text(encoding="utf-8"))
    if not isinstance(data.get("dependencies"), list):
        raise SystemExit("Missing dependency audit result")
    today = datetime.now(UTC).date().isoformat()
    blocked: list[str] = []
    reviewed = 0
    for dependency in data["dependencies"]:
        if "skip_reason" in dependency:
            # Editable application package is not a published third-party distribution.
            if dependency.get("name") not in {"zooffer", "zooffer-bot"}:
                blocked.append(f"Unverified dependency: {dependency.get('name')}")
            continue
        name, version = dependency["name"], dependency["version"]
        for vuln in dependency.get("vulns", []):
            ids = {vuln["id"], *vuln.get("aliases", [])}
            if (
                name.lower() == "pillow"
                and version == "13.0.0"
                and {KNOWN_ID, KNOWN_ALIAS} & ids
                and not vuln.get("fix_versions")
                and today < REVIEW_BEFORE
            ):
                reviewed += 1
                print(
                    "::warning title=Known unresolved Pillow advisory::"
                    f"{KNOWN_ID} / {KNOWN_ALIAS}; no fixed version listed. "
                    f"Restricted image decoding and no ImageMath path; review before {REVIEW_BEFORE}."
                )
            else:
                blocked.append(
                    f"{name} {version}: {vuln['id']} (fix: {vuln.get('fix_versions')})"
                )
    print(
        f"Known explicitly reviewed advisory count: {reviewed}; blocking findings: {len(blocked)}"
    )
    for finding in blocked:
        print(f"::error::{finding}")
    return bool(blocked)


if __name__ == "__main__":
    raise SystemExit(main())
