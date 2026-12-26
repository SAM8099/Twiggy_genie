"""Brevo transactional email helper for 1-hour signup consent and order lifecycle updates."""
import html
import logging
import threading
import time

import httpx

from app import config
from database import models as m
from database.config import Session
from services.errors import DomainError

log = logging.getLogger("twiggy.mailer")
BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def is_configured() -> bool:
    return bool(config.BREVO_API_KEY and config.MAIL_FROM_EMAIL)


def send_email(to_email: str, subject: str, body_html: str) -> None:
    if not is_configured() or to_email.endswith("@test.local"):
        return
    resp = httpx.post(
        BREVO_URL,
        headers={"api-key": config.BREVO_API_KEY, "Content-Type": "application/json"},
        json={
            "sender": {"name": config.MAIL_FROM_NAME, "email": config.MAIL_FROM_EMAIL},
            "to": [{"email": to_email}],
            "subject": subject,
            "htmlContent": body_html,
        },
        timeout=15,
    )
    resp.raise_for_status()


def send_signup_consent(to_email: str, token: str) -> None:
    link = f"{config.FRONTEND_URL}/?verify={token}"
    safe_link = html.escape(link, quote=True)
    body = (
        "<p>Hi,</p>"
        "<p>Click below to confirm your email and finish signing up for Twiggy Genie. "
        "This link expires in 1 hour.</p>"
        f'<p><a href="{safe_link}">Yes, confirm my signup</a></p>'
        "<p>If you did not request this, ignore this email and no account will be created.</p>"
    )
    try:
        send_email(to_email, "Confirm your Twiggy Genie signup", body)
    except Exception as e:
        log.warning("Failed to send signup email to %s: %s", to_email, e)
        raise DomainError("email_failed", "Could not send confirmation email. Please try again.", 502)


def _deliver_and_notify(order_id: str, to_email: str, restaurant: str, total: int, address: str) -> None:
    try:
        send_email(
            to_email,
            f"Order {order_id} placed - Twiggy Genie",
            f"<p>Your order <b>{html.escape(order_id)}</b> from <b>{html.escape(restaurant)}</b> "
            f"(₹{total}) to {html.escape(address)} has been placed.</p>",
        )
    except Exception as e:
        log.warning("Placed email failed for %s: %s", order_id, e)

    time.sleep(4 * config.SIM_STEP)
    try:
        with Session() as db:
            order = db.get(m.Order, order_id)
            if not order or order.cancelled:
                return
        send_email(
            to_email,
            f"Order {order_id} delivered - Twiggy Genie",
            f"<p>Your order <b>{html.escape(order_id)}</b> from <b>{html.escape(restaurant)}</b> "
            f"(₹{total}) has been delivered to {html.escape(address)}. Enjoy your meal!</p>",
        )
    except Exception as e:
        log.warning("Delivered email failed for %s: %s", order_id, e)


def schedule_order_emails(order_id: str, user_email: str, restaurant: str, total: int, address: str) -> None:
    if not is_configured() or user_email.endswith("@test.local"):
        return
    threading.Thread(
        target=_deliver_and_notify,
        args=(order_id, user_email, restaurant, total, address),
        daemon=True,
    ).start()
