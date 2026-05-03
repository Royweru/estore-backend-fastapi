from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.main import app


def _normalized_json(raw: str) -> str:
    parsed = json.loads(raw)
    return json.dumps(parsed, sort_keys=True, separators=(",", ":"))


def main() -> int:
    repo_root = BACKEND_ROOT.parent
    target = repo_root / "frontend" / "openapi.json"

    if not target.exists():
        print("Missing frontend/openapi.json. Run: python scripts/export_openapi.py")
        return 1

    expected = json.dumps(app.openapi(), sort_keys=True, separators=(",", ":"))
    actual = _normalized_json(target.read_text(encoding="utf-8"))

    if expected != actual:
        print("OpenAPI snapshot is out of date.")
        print("Run: python scripts/export_openapi.py")
        return 1

    print("OpenAPI snapshot is in sync.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
