"""Outbound SMS notifications.

Thin wrapper over the lazy Kavenegar client so callers never have to repeat the
try/except. SMS failures are logged, never raised — a notification must not
break the action that triggered it (enrollment, matching, etc.).
"""
import logging

from Accounts.sms import get_sms_client

logger = logging.getLogger(__name__)

SENDER = '2000660110'


def send_sms(phone, message):
    """Send a plain SMS. Returns True on success, False on any failure."""
    if not phone:
        return False
    try:
        get_sms_client().sms_send({'sender': SENDER, 'receptor': phone, 'message': message})
        return True
    except Exception as exc:  # noqa: BLE001 - notifications must never raise
        logger.error("SMS to %s failed: %s", phone, exc)
        return False
