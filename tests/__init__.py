"""
Test package. The backend modules import each other as `utils.*`, as they do when
uvicorn runs from the `backend` directory, so that directory is added to the path.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
