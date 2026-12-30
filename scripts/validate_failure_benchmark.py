"""Validate acquired REL-008 benchmark artifacts before classifier evaluation."""
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from relion_api.services.benchmark import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
