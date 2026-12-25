
import json
import time
import argparse

from datetime import datetime, timezone
from loguru import logger

from config.settings import (
    validate_settings,
    RAW_DIR,
    FETCH_INTERVAL,
    MAX_PAGES,
    LOG_LEVEL
)

from publisher.otx_client import OTXClient


logger.remove()

logger.add(
    "logs/publisher.log",
    rotation="5 MB",
    level=LOG_LEVEL
)

logger.add(
    lambda message: print(message, end=""),
    level=LOG_LEVEL
)


def run_once():

    validate_settings()

    client = OTXClient()

    try:
        logger.info("Connecting to AlienVault OTX...")

        result = client.fetch_pulses(MAX_PAGES)

        fetched_at = datetime.now(timezone.utc)

        timestamp = fetched_at.strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        output_file = RAW_DIR / f"otx_pulses_{timestamp}.json"

        output_data = {
            "fetched_at_utc": fetched_at.isoformat(),
            "source": "AlienVault OTX",
            "endpoint": result["endpoint"],
            "page_count": result["page_count"],
            "pulse_count": len(result["pulses"]),
            "results": result["pulses"]
        }

        with open(output_file, "w", encoding="utf-8") as file:
            json.dump(
                output_data,
                file,
                indent=4,
                ensure_ascii=False
            )

        logger.success(
            f"Successfully retrieved {len(result['pulses'])} pulses."
        )

        logger.success(f"Saved raw data: {output_file}")

        return {
            "raw_file": output_file,
            "pulse_count": len(result["pulses"]),
            "page_count": result["page_count"],
            "fetched_at": fetched_at
        }

    except Exception:
        logger.exception("OTX extraction failed.")
        raise

    finally:
        client.close()


def main():

    parser = argparse.ArgumentParser(
        description="CyberSentinel OTX Publisher"
    )

    parser.add_argument(
        "--loop",
        action="store_true",
        help="Run repeatedly using FETCH_INTERVAL."
    )

    args = parser.parse_args()

    if not args.loop:
        run_once()
        return

    while True:

        try:
            run_once()

        except Exception:
            logger.error("Extraction cycle failed. Will retry later.")

        logger.info(
            f"Next extraction in {FETCH_INTERVAL} seconds."
        )

        time.sleep(FETCH_INTERVAL)


if __name__ == "__main__":
    main()
