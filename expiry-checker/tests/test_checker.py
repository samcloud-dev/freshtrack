from datetime import UTC, date, datetime

import checker


def test_asks_api_for_the_toronto_date_not_the_utc_date(fake_api):
    # 02:00 UTC on 16 Dec is 9 p.m. on 15 Dec in Toronto.
    now = datetime(2026, 12, 16, 2, 0, tzinfo=UTC)

    checker.run(fake_api, now=now, tz="America/Toronto")

    assert fake_api.asked_for == [date(2026, 12, 15)]
