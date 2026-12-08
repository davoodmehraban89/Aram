"""Windows test-only browser launcher: never print the one-use launch token."""
import os
import sys
from pathlib import Path

Path(os.environ["ARAM_TEST_URL_FILE"]).write_text(sys.argv[1], encoding="utf-8")
