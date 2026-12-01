"""Durable, purpose-bound mail challenges. Reconstruct the bearer only during delivery."""

import hashlib
import hmac
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage

from sqlalchemy import select

from .models.base import new_id, utcnow
from .models.identity import AccountChallenge, MailDelivery


def bearer(settings, challenge):
    message = f"relay-mail-v1:{challenge.id}:{challenge.purpose}".encode()
    return hmac.new(settings.secret_key.encode(), message, hashlib.sha256).hexdigest()


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


async def queue_challenge(session, settings, purpose, email, **scope):
    challenge = AccountChallenge(
        id=new_id(),
        purpose=purpose,
        email=email,
        expires_at=utcnow() + timedelta(hours=1 if purpose == "reset" else 24),
        **scope,
    )
    challenge.digest = digest(bearer(settings, challenge))
    session.add(challenge)
    await session.flush()
    session.add(MailDelivery(challenge_id=challenge.id))
    return challenge


def _send_message(settings, challenge, capture):
    url = f"{settings.canonical_origin}/?action={challenge.purpose}#token={bearer(settings, challenge)}"
    if capture:
        capture(challenge.email, challenge.purpose, url)
    else:
        message = EmailMessage()
        message["From"] = settings.mail_sender
        message["To"] = challenge.email
        message["Subject"] = {
            "verify": "Verify your Curious Relay email",
            "reset": "Reset your Curious Relay password",
            "invite": "Join your family on Curious Relay",
        }[challenge.purpose]
        message.set_content(f"Open this link to continue. It can be used once.\n\n{url}")
        with smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port, timeout=10, context=ssl.create_default_context()
        ) as smtp:
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(message)


def _permanent_rejection(error):
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        return all(500 <= reply[0] < 600 for reply in error.recipients.values())
    return isinstance(error, smtplib.SMTPDataError) and 500 <= error.smtp_code < 600


def deliver_pending(db, settings, capture=None, *, limit=16):
    if not capture and not settings.smtp_host:
        return
    for _ in range(limit):
        delivery = db.scalar(
            select(MailDelivery)
            .where(MailDelivery.status == "pending", MailDelivery.next_attempt_at <= utcnow())
            .order_by(MailDelivery.next_attempt_at, MailDelivery.id)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if delivery is None:
            return
        challenge = db.get(AccountChallenge, delivery.challenge_id)
        if challenge.used or challenge.expires_at <= utcnow():
            delivery.status = "expired"
        else:
            delivery.attempts += 1
            try:
                _send_message(settings, challenge, capture)
            except OSError as error:
                if _permanent_rejection(error) or delivery.attempts >= 12:
                    delivery.status = "failed"
                else:
                    seconds = min(3600, 30 * 2 ** (delivery.attempts - 1))
                    delivery.next_attempt_at = utcnow() + timedelta(seconds=seconds)
            else:
                delivery.status, delivery.sent_at = "sent", utcnow()
        db.commit()
