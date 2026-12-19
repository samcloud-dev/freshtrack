"""The only file in expiry-checker that sends email.

Uses Python's built-in smtplib. No login or encryption yet: that is fine for
Mailpit on this computer, and must be added before using a real mail provider.
"""

import smtplib
from email.message import EmailMessage

# Give up on a silent mail server instead of leaving the job hanging.
TIMEOUT_SECONDS = 10


def send_email(subject, body, sender, recipient, host, port):
    """Send one plain-text email. Any problem raises an error, so the job fails."""
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = recipient
    message.set_content(body)
    with smtplib.SMTP(host, port, timeout=TIMEOUT_SECONDS) as smtp:
        smtp.send_message(message)
