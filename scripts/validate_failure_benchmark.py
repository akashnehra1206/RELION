"""Validate acquired REL-008 benchmark artifacts before classifier evaluation."""
from pathlib import Path

from relion_api.services.benchmark import main


if __name__ == "__main__":
    raise SystemExit(main())
