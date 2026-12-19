"""The words used in the reminder email.

FreshTrack describes dates only. It never says whether food is safe to eat.
"""

NAMES = {"best_before": "Best before date", "expiration": "Expiration date"}

# Best before is about quality; an expiration date is stricter. So the advice differs.
PASSED_ADVICE = {
    "best_before": "Check it before using.",
    "expiration": "Follow the guidance on the label.",
}


def date_line(date_type, label_date, today):
    """For example 'Best before date in 2 days'."""
    name = NAMES[date_type]
    days_left = (label_date - today).days
    if days_left == 0:
        return f"{name} is today"
    count = abs(days_left)
    days = "1 day" if count == 1 else f"{count} days"
    if days_left > 0:
        return f"{name} in {days}"
    return f"{name} passed {days} ago. {PASSED_ADVICE[date_type]}"
