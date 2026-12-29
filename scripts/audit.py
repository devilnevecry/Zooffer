"""Report every pip-audit finding, including the short-lived exception in docs/OPERATIONS.md."""

import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

report = Path("audit.json")
check = subprocess.run(
    [sys.executable, "-m", "pip_audit", "--local", "-f", "json"],
    stdout=subprocess.PIPE,
    check=False,
)
report.write_bytes(check.stdout)
if check.returncode not in (0, 1):
    sys.exit(check.returncode)
packages = json.loads(check.stdout)["dependencies"]
if not packages:
    raise RuntimeError("No packages checked")
found = 0
for pkg in packages:
    if "skip_reason" in pkg:
        raise RuntimeError(pkg["name"] + " was skipped")
    for issue in pkg["vulns"]:
        found += 1
        print(pkg["name"], pkg["version"], issue["id"], issue["fix_versions"])
        if (
            pkg["name"] == "pillow"
            and pkg["version"] == "13.0.0"
            and issue["id"] == "CVE-2026-137940"
            and not issue["fix_versions"]
            and datetime.now(UTC) < datetime(2027, 1, 12, tzinfo=UTC)
        ):
            print("::warning::ImageMath not used, TIFF denied. Recheck by 2027-01-12.")
        else:
            sys.exit(1)
if check.returncode and not found:
    sys.exit(check.returncode)
print(len(packages), "packages checked,", found, "advisories")
