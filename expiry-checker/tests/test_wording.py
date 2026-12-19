"""The email wording rules from docs/architecture.md, section 4 (Flow B)."""

from datetime import date, timedelta

import pytest
import wording

TODAY = date(2026, 12, 15)


@pytest.mark.parametrize(
    ("date_type", "days_left", "expected"),
    [
        ("best_before", 3, "Best before date in 3 days"),
        ("best_before", 1, "Best before date in 1 day"),
        ("best_before", 0, "Best before date is today"),
        (
            "best_before",
            -1,
            "Best before date passed 1 day ago. Check it before using.",
        ),
        ("expiration", 3, "Expiration date in 3 days"),
        ("expiration", 1, "Expiration date in 1 day"),
        ("expiration", 0, "Expiration date is today"),
        (
            "expiration",
            -2,
            "Expiration date passed 2 days ago. Follow the guidance on the label.",
        ),
    ],
)
def test_date_line(date_type, days_left, expected):
    label_date = TODAY + timedelta(days=days_left)

    assert wording.date_line(date_type, label_date, TODAY) == expected
