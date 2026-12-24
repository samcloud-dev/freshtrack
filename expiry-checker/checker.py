"""FreshTrack expiry-checker: asks the api which items are due and emails the household."""

import logging
import os
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import digest
import mailer
from api_client import ApiClient

log = logging.getLogger("checker")

SETTING_NAMES = (
    "API_URL",
    "SMTP_HOST",
    "SMTP_PORT",
    "MAIL_FROM",
    "MAIL_TO",
    "HOUSEHOLD_TIMEZONE",
)


def load_settings(environ):
    """Read every setting, or stop with the name of the first missing one.

    The error names the setting, never its value, so the household address stays out of logs.
    """
    settings = {}
    for name in SETTING_NAMES:
        value = environ.get(name, "")
        if not value:
            raise RuntimeError(f"{name} is not set")
        settings[name] = value
    settings["SMTP_PORT"] = int(settings["SMTP_PORT"])
    return settings


def run(api, now, tz, send):
    """Ask the api for items due on the household's date, not the server's.

    now:  the current moment with a time zone attached (the CronJob passes UTC).
    tz:   the household's time zone name, e.g. "America/Toronto".
    send: sends one email, send(subject, body).
    """
    today = now.astimezone(ZoneInfo(tz)).date()
    items = api.due_items(today)
    if not items:
        log.info("0 items due, no email sent")
        return
    subject, body = digest.build_email(items, today)
    send(subject, body)
    count = "1 item" if len(items) == 1 else f"{len(items)} items"
    log.info("%s due, email sent", count)


def main():
    """What the CronJob runs: read settings, check once, exit. Any error fails the Job."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    settings = load_settings(os.environ)

    def send(subject, body):
        mailer.send_email(
            subject=subject,
            body=body,
            sender=settings["MAIL_FROM"],
            recipient=settings["MAIL_TO"],
            host=settings["SMTP_HOST"],
            port=settings["SMTP_PORT"],
        )

    run(
        ApiClient(settings["API_URL"]),
        now=datetime.now(UTC),
        tz=settings["HOUSEHOLD_TIMEZONE"],
        send=send,
    )


if __name__ == "__main__":
    main()
