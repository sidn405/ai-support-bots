# packages/core/brands.py
import json, os
from pathlib import Path
from typing import Dict, Any, List

class BrandStore:
    """
    File-based brand registry used by Tier 1.
    - Prefers BRANDS_DIR env var if set (absolute or relative).
    - Otherwise falls back to the /brands folder next to the Tier 1 service.
    """

    def __init__(self, base_dir: str | None = None):
        # If caller passes a path, use it
        if base_dir:
            self.base_dir = Path(base_dir)
        else:
            # 1) env var (if provided)
            env_dir = os.getenv("BRANDS_DIR")
            if env_dir:
                self.base_dir = Path(env_dir)
            else:
                # 2) default: services/tier1_faq/brands (relative to this repo layout)
                # resolve relative to this file to survive different working dirs
                self.base_dir = Path(__file__).resolve().parents[2] / "services" / "tier1_faq" / "brands"

        self.base_dir.mkdir(parents=True, exist_ok=True)

    def list_ids(self) -> List[str]:
        try:
            return [p.stem for p in self.base_dir.glob("*.json")]
        except Exception:
            return []

    def get(self, company_id: str) -> Dict[str, Any] | None:
        path = self.base_dir / f"{company_id}.json"
        if not path.exists():
            return None
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def put(self, company_id: str, data: Dict[str, Any]):
        path = self.base_dir / f"{company_id}.json"
        with path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
