import json

from .config import ROOT
from .main import app

if __name__ == "__main__":
    (ROOT / "apps/api/openapi.json").write_text(
        json.dumps(app.openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    )
