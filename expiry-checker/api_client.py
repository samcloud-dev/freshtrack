"""The only file in expiry-checker that talks to the api.

Uses Python's built-in urllib, so the checker needs no extra HTTP package.
"""

import json
import urllib.request

# Give up on a slow api instead of leaving the job hanging.
TIMEOUT_SECONDS = 5


class ApiError(Exception):
    """The api could not be reached, or its answer could not be used."""


class ApiClient:
    def __init__(self, base_url):
        # Only plain web addresses: never file:// or other schemes.
        if not base_url.startswith(("http://", "https://")):
            raise ValueError("API_URL must start with http:// or https://")
        self.base_url = base_url.rstrip("/")

    def due_items(self, today):
        """Items the api says are due on this date. Raises ApiError on any problem."""
        request = urllib.request.Request(
            f"{self.base_url}/items/due?today={today.isoformat()}"
        )
        try:
            # The scheme is checked in __init__, so this only opens http(s) URLs.
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # nosec B310
                body = json.load(response)
        except (OSError, ValueError) as exc:
            # Never return [] here: that would look like "nothing is due".
            raise ApiError(
                f"could not get due items: {exc.__class__.__name__}"
            ) from exc
        # "Nothing is due" is an empty list. Anything that is not a list is a bad answer.
        if not isinstance(body, dict) or not isinstance(body.get("items"), list):
            raise ApiError("could not get due items: unexpected answer from the api")
        return body["items"]
