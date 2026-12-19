"""The reminder email's subject and body, built from fake items."""

from datetime import date

import digest

TODAY = date(2026, 12, 15)

MILK = {
    "name": "Test milk",
    "quantity": "1 carton",
    "location": "fridge",
    "label_date": "2026-12-14",
    "date_type": "best_before",
}
YOGURT = {
    "name": "Test yogurt",
    "quantity": "4 cups",
    "location": "fridge",
    "label_date": "2026-12-18",
    "date_type": "expiration",
}


def test_email_lists_every_item_in_the_order_given():
    subject, body = digest.build_email([MILK, YOGURT], TODAY)

    assert subject == "FreshTrack: 2 items to check"
    assert body == (
        "Test milk (1 carton, fridge)\n"
        "Best before date passed 1 day ago. Check it before using.\n"
        "\n"
        "Test yogurt (4 cups, fridge)\n"
        "Expiration date in 3 days\n"
    )


def test_subject_says_item_for_one():
    subject, _ = digest.build_email([MILK], TODAY)

    assert subject == "FreshTrack: 1 item to check"
