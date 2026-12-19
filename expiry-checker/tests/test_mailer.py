"""Sending the email, with the mail server replaced so nothing is really sent."""

import mailer
import pytest


def send_test_email():
    mailer.send_email(
        subject="FreshTrack: 1 item to check",
        body="Test milk\n",
        sender="freshtrack@example.test",
        recipient="household@example.test",
        host="mail.test",
        port=1025,
    )


def test_email_is_handed_to_the_mail_server(monkeypatch):
    connected_to = []
    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            connected_to.append((host, port))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def send_message(self, message):
            sent.append(message)

    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)

    send_test_email()

    assert connected_to == [("mail.test", 1025)]
    assert len(sent) == 1
    assert sent[0]["Subject"] == "FreshTrack: 1 item to check"
    assert sent[0]["From"] == "freshtrack@example.test"
    assert sent[0]["To"] == "household@example.test"
    assert sent[0].get_content() == "Test milk\n"


def test_mail_server_down_raises_an_error(monkeypatch):
    def refuse(host, port, timeout):
        raise ConnectionRefusedError

    monkeypatch.setattr(mailer.smtplib, "SMTP", refuse)

    with pytest.raises(ConnectionRefusedError):
        send_test_email()
