"""FreshTrack expiry-checker: asks the api which items are due today.

For now this only works out the household's date. Email comes later.
"""

from zoneinfo import ZoneInfo


def run(api, now, tz):
    """Ask the api for items due on the household's date, not the server's.

    now: the current moment with a time zone attached (the CronJob passes UTC).
    tz:  the household's time zone name, e.g. "America/Toronto".
    """
    today = now.astimezone(ZoneInfo(tz)).date()
    return api.due_items(today)
