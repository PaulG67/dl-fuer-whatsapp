import os
import tempfile
from pathlib import Path

_root = Path(tempfile.mkdtemp(prefix="dl-fuer-whatsapp-"))
os.environ["DOWNLOAD_DIR"] = str(_root / "downloads")
os.environ["CONFIG_DIR"] = str(_root / "config")
