"""Align backend: multi-agent meeting-to-action system."""
import os

try:  # load .env from the repo root or backend/ when python-dotenv is installed
    from dotenv import load_dotenv
    here = os.path.dirname(__file__)
    for path in (os.path.join(here, "..", "..", ".env"), os.path.join(here, "..", ".env")):
        load_dotenv(path, override=False)
except ImportError:
    pass
