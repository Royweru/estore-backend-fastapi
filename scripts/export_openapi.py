from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.main import app


def export_openapi(target: Path) -> None:
    schema = app.openapi()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(schema, indent=2, sort_keys=True), encoding="utf-8")


def main() -> None:
    repo_root = BACKEND_ROOT.parent
    target = repo_root / "frontend" / "openapi.json"
    export_openapi(target)
    print(f"OpenAPI exported to {target}")


if __name__ == "__main__":
    main()
