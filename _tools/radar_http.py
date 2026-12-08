"""Shared, bounded HTTP client for Radar's paper sources and optional summaries."""
from email.utils import parsedate_to_datetime
import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

MAX_RESPONSE_BYTES = 18_000_000
USER_AGENT = "XinlinGe-ResearchRadar/1.0 (https://ceiling-dsk.github.io/EDPS_XinlinGe/radar/)"


class RadarError(RuntimeError):
    pass


class RateLimitError(RadarError):
    def __init__(self, message, candidates=()):
        super().__init__(message)
        self.candidates = list(candidates)


def get_json(url, *, headers=None, payload=None, opener=urlopen, sleeper=time.sleep):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(url, data=body, headers={"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})})
    for attempt in range(4):
        try:
            with opener(request, timeout=45) as response:
                data = response.read(MAX_RESPONSE_BYTES + 1)
            if len(data) > MAX_RESPONSE_BYTES:
                raise RadarError("API response exceeded the safety size limit")
            return json.loads(data)
        except HTTPError as exc:
            if exc.code == 429:
                # Stop using this service for the run, even when Retry-After is long.
                raise RateLimitError("API request rate-limited (HTTP 429)") from exc
            if exc.code not in (500, 502, 503, 504) or attempt == 3:
                # Do not print request URL or body: credentials may be present.
                raise RadarError(f"API request failed with HTTP {exc.code}") from exc
            retry_after = exc.headers.get("Retry-After", "")
            delay = 2 ** (attempt + 1)
            if retry_after:
                try:
                    if re.fullmatch(r"\d+(?:\.\d+)?", retry_after):
                        delay = float(retry_after)
                    else:
                        delay = parsedate_to_datetime(retry_after).timestamp() - time.time()
                except (ValueError, TypeError, OverflowError, OSError):
                    pass
            if delay > 30:
                raise RadarError(f"API requested a longer pause after HTTP {exc.code}") from exc
            sleeper(max(0, delay))
        except (URLError, TimeoutError, OSError) as exc:
            if attempt == 3:
                raise RadarError("API network request failed after retries") from exc
            sleeper(2 ** (attempt + 1))
        except (ValueError, UnicodeDecodeError) as exc:
            raise RadarError("API returned invalid JSON") from exc
    raise RadarError("API request failed")
