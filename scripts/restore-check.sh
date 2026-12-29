#!/usr/bin/env bash
set -euo pipefail
[[ $# -eq 1 ]] || { echo "Usage: $0 /path/to/trusted-backup.tar.gz" >&2; exit 2; }
# Never restore over a live application. This validates one trusted archive in a disposable DB.
archive=$(realpath -- "$1")
tmp=$(mktemp -d)
name=zooffer-restore-check-$(openssl rand -hex 6)
trap 'docker rm -f "$name" >/dev/null 2>&1 || true; rm -rf -- "$tmp"' EXIT
python3 - "$archive" "$tmp" <<'PY'
import sys, tarfile
from pathlib import Path
allowed = {"database.dump", "media.tar", "SHA256SUMS"}
with tarfile.open(sys.argv[1], "r:gz") as tar:
    members = tar.getmembers()
    assert {m.name for m in members} == allowed and len(members)==3
    for m in members:
        assert m.isfile()
        with (Path(sys.argv[2])/m.name).open("wb") as out:
            src = tar.extractfile(m)
            assert src is not None
            import shutil
            shutil.copyfileobj(src,out)
PY
(cd "$tmp"; sha256sum --check SHA256SUMS)
docker run -d --name "$name" --network none -e POSTGRES_PASSWORD=disposable-check postgres:16-alpine >/dev/null
for _ in $(seq 1 30); do docker exec "$name" pg_isready -U postgres >/dev/null 2>&1 && break; sleep 1; done
docker exec -i "$name" pg_restore --exit-on-error --no-owner --no-acl -U postgres -d postgres < "$tmp/database.dump"
tar -tf "$tmp/media.tar" >/dev/null
echo "Disposable database restore and media tar listing passed; this did not modify production."
