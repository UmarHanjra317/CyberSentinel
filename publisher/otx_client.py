import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from config.settings import OTX_API_KEY, OTX_BASE_URL


class OTXClient:

    def __init__(self):
        self.session = requests.Session()

        self.session.headers.update({
            "X-OTX-API-KEY": OTX_API_KEY,
            "Accept": "application/json",
            "User-Agent": "CyberSentinel/1.0"
        })

        retry_strategy = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET"],
            respect_retry_after_header=True
        )

        adapter = HTTPAdapter(max_retries=retry_strategy)

        self.session.mount("https://", adapter)

    def fetch_pulses(self, max_pages=3):

        endpoints = [
            f"{OTX_BASE_URL}/pulses/subscribed?page=1",
            f"{OTX_BASE_URL}/pulses/activity?limit=20"
        ]

        last_error = None

        for endpoint in endpoints:

            try:
                all_pulses = []
                page_count = 0
                next_url = endpoint

                while next_url and page_count < max_pages:

                    response = self.session.get(
                        next_url,
                        timeout=30
                    )

                    response.raise_for_status()

                    data = response.json()

                    if not isinstance(data, dict):
                        raise ValueError("Unexpected OTX response format.")

                    results = data.get("results", [])

                    if not isinstance(results, list):
                        raise ValueError("Invalid results field in OTX response.")

                    all_pulses.extend(results)
                    page_count += 1

                    next_url = data.get("next")

                return {
                    "endpoint": endpoint,
                    "page_count": page_count,
                    "pulses": all_pulses
                }

            except requests.RequestException as error:
                last_error = error

            except ValueError as error:
                last_error = error

        raise RuntimeError(
            f"Unable to retrieve OTX pulses: {last_error}"
        )

    def close(self):
        self.session.close()
