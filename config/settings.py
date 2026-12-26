import os
import tempfile
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent

load_dotenv(ROOT_DIR / ".env")

OTX_API_KEY = os.getenv("OTX_API_KEY", "").strip()

OTX_BASE_URL = os.getenv(
    "OTX_BASE_URL",
    "https://otx.alienvault.com/api/v1"
).rstrip("/")

FETCH_INTERVAL = int(os.getenv("FETCH_INTERVAL", "300"))
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
MAX_PAGES = int(os.getenv("MAX_PAGES", "3"))

# Use writable temporary storage on Vercel.
if os.getenv("VERCEL") == "1":
    DATA_ROOT = Path(tempfile.gettempdir()) / "cybersentinel"
else:
    DATA_ROOT = ROOT_DIR

RAW_DIR = DATA_ROOT / "data" / "raw"
PROCESSED_DIR = DATA_ROOT / "data" / "processed"
LOG_DIR = DATA_ROOT / "logs"

for directory in [RAW_DIR, PROCESSED_DIR, LOG_DIR]:
    directory.mkdir(parents=True, exist_ok=True)


def validate_settings():
    if not OTX_API_KEY or OTX_API_KEY == "YOUR_ACTUAL_API_KEY":
        raise ValueError(
            "OTX_API_KEY is missing. Configure it in the .env file."
        )

    if FETCH_INTERVAL <= 0:
        raise ValueError("FETCH_INTERVAL must be positive.")

    if MAX_PAGES <= 0:
        raise ValueError("MAX_PAGES must be positive.")
