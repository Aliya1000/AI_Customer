import os
import sys
from pathlib import Path

# Set the test environment name.
os.environ["ENVIRONMENT"] = "test"

# Ensure root is in sys.path
root_dir = str(Path(__file__).resolve().parent)
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)
