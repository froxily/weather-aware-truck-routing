"""One small HTTP helper shared by every outside service."""

import logging
import threading
import time

import httpx

from ..errors import ServiceUnavailable

log = logging.getLogger(__name__)

# No key, account or personal detail is ever sent, only this generic name.
_client = httpx.Client(
    headers={"User-Agent": "weather-aware-truck-routing/1.0"},
    timeout=httpx.Timeout(20, connect=5),
    limits=httpx.Limits(max_connections=20),
)


LONGEST_WAIT_SECONDS = 60


class Service:
    """An outside API that is called politely and fails in a way people can read."""

    def __init__(self, name: str, base_url: str, seconds_between_calls: float = 0):
        self.name = name
        self.base_url = base_url
        self._gap = seconds_between_calls
        self._next_call = 0.0
        self._lock = threading.Lock()

    def request(self, method: str, path: str, **kwargs) -> httpx.Response:
        """Send a request, trying once more if the service drops it (but not if it is slow).

        Answers with a 4xx code are returned, because each API explains its own.
        """
        for attempt in (1, 2):
            self._wait_for_turn()
            try:
                response = _client.request(method, self.base_url + path, **kwargs)
            except httpx.ReadTimeout:
                log.warning("%s took too long", self.name)
                break
            except httpx.HTTPError as error:
                log.warning("%s failed on try %s: %s", self.name, attempt, type(error).__name__)
                continue
            if response.status_code == 429:
                wait = _seconds_to_wait(response)
                if attempt == 1 and wait <= LONGEST_WAIT_SECONDS:
                    log.info("%s asked us to wait %s seconds", self.name, wait)
                    time.sleep(wait)
                    continue
                raise ServiceUnavailable(
                    f"The free {self.name} service has reached its limit. Please try again later."
                )
            if response.status_code < 500:
                return response
            log.warning("%s answered %s on try %s", self.name, response.status_code, attempt)
        raise ServiceUnavailable(f"The {self.name} service is not answering. Please try again.")

    def _wait_for_turn(self) -> None:
        with self._lock:
            now = time.monotonic()
            start = max(now, self._next_call)
            self._next_call = start + self._gap
        time.sleep(start - now)


def _seconds_to_wait(response: httpx.Response) -> float:
    try:
        return float(response.headers["Retry-After"])
    except (KeyError, ValueError):
        return float("inf")
