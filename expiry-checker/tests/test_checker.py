import logging
from datetime import UTC, date, datetime

import checker
import pytest


def test_asks_api_for_the_toronto_date_not_the_utc_date(fake_api, fake_send):
    # 02:00 UTC on 16 Dec is 9 p.m. on 15 Dec in Toronto.
    now = datetime(2026, 12, 16, 2, 0, tzinfo=UTC)

    checker.run(fake_api, now=now, tz="America/Toronto", send=fake_send)

    assert fake_api.asked_for == [date(2026, 12, 15)]


def test_logs_a_summary_when_nothing_is_due(fake_api, fake_send, caplog):
    caplog.set_level(logging.INFO)
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)

    checker.run(fake_api, now=now, tz="America/Toronto", send=fake_send)

    assert "0 items due, no email sent" in caplog.text


MILK = {
    "name": "Test milk",
    "quantity": "1 carton",
    "location": "fridge",
    "label_date": "2026-12-17",
    "date_type": "best_before",
}


def test_sends_one_email_built_by_the_digest_when_items_are_due(fake_api, fake_send):
    fake_api.due = [MILK]
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)  # 7 a.m. on 16 Dec in Toronto

    checker.run(fake_api, now=now, tz="America/Toronto", send=fake_send)

    assert fake_send.sent == [
        (
            "FreshTrack: 1 item to check",
            "Test milk (1 carton, fridge)\nBest before date in 1 day\n",
        )
    ]


@pytest.mark.parametrize(
    ("count", "summary"),
    [(1, "1 item due, email sent"), (2, "2 items due, email sent")],
)
def test_logs_how_many_items_were_emailed(fake_api, fake_send, caplog, count, summary):
    caplog.set_level(logging.INFO)
    fake_api.due = [MILK] * count
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)

    checker.run(fake_api, now=now, tz="America/Toronto", send=fake_send)

    assert summary in caplog.text


SETTINGS = {
    "API_URL": "http://api.test:5000",
    "SMTP_HOST": "mail.test",
    "SMTP_PORT": "1025",
    "MAIL_FROM": "freshtrack@example.test",
    "MAIL_TO": "household@example.test",
    "HOUSEHOLD_TIMEZONE": "America/Toronto",
}


def test_reads_every_setting_from_the_environment():
    settings = checker.load_settings(SETTINGS)

    assert settings == {**SETTINGS, "SMTP_PORT": 1025}


@pytest.mark.parametrize("missing", sorted(SETTINGS))
def test_a_missing_setting_stops_the_run_and_names_it(missing):
    environ = {name: value for name, value in SETTINGS.items() if name != missing}

    with pytest.raises(RuntimeError, match=f"^{missing} is not set$"):
        checker.load_settings(environ)


def test_main_emails_the_configured_address_with_the_configured_server(monkeypatch):
    for name, value in SETTINGS.items():
        monkeypatch.setenv(name, value)
    asked = []
    sent = []

    class OneItemApi:
        def __init__(self, base_url):
            asked.append(base_url)

        def due_items(self, today):
            return [MILK]

    def record_email(**email):
        sent.append(email)

    monkeypatch.setattr(checker, "ApiClient", OneItemApi)
    monkeypatch.setattr(checker.mailer, "send_email", record_email)

    checker.main()

    assert asked == ["http://api.test:5000"]
    assert len(sent) == 1
    assert sent[0]["sender"] == "freshtrack@example.test"
    assert sent[0]["recipient"] == "household@example.test"
    assert (sent[0]["host"], sent[0]["port"]) == ("mail.test", 1025)
