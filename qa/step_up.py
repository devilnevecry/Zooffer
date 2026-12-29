"""Use the actual offline enrollment command for a disposable browser-test account."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import UUID

import pyotp

from qa.conftest import require_test

require_test()
account = UUID(sys.argv[1])
role = sys.argv[2]
with tempfile.TemporaryDirectory(dir=".local") as directory:
    provision = Path(directory) / "enroll"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "zooffer.operator",
            str(account),
            role,
            "--reason",
            "QA-E2E",
            "--provision",
            str(provision),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    assert os.stat(provision).st_mode & 0o077 == 0
    totp = pyotp.parse_uri(provision.read_text())
    if not isinstance(totp, pyotp.TOTP):
        raise ValueError("TOTP required")
    sys.stdout.write(totp.now())
