"""Builds the reminder email's subject and body. Sending it is a separate step."""

from datetime import date

import wording


def build_email(items, today):
    """Returns (subject, body). Items keep the api's order: oldest date first."""
    # Only the count goes in the subject, so food names stay out of notifications.
    count = "1 item" if len(items) == 1 else f"{len(items)} items"
    subject = f"FreshTrack: {count} to check"
    body = "\n".join(_item_text(item, today) for item in items)
    return subject, body


def _item_text(item, today):
    """Two lines for one item: what and where it is, then its date."""
    label_date = date.fromisoformat(item["label_date"])
    line = wording.date_line(item["date_type"], label_date, today)
    return f"{item['name']} ({item['quantity']}, {item['location']})\n{line}\n"
