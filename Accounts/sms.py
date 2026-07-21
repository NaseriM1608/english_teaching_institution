"""Lazy Kavenegar SMS client.

Building the client at import time (as the old ``sms_api = KavenegarAPI(...)``
module globals did) took the whole app down when ``SMS_API_KEY`` was missing.
This defers construction to first use and fails with a clear error instead.
"""
import os

from kavenegar import KavenegarAPI

_client = None


def get_sms_client():
    """Return a cached KavenegarAPI client, building it on first use.

    Raises RuntimeError if ``SMS_API_KEY`` is not configured.
    """
    global _client
    if _client is None:
        api_key = os.getenv('SMS_API_KEY')
        if not api_key:
            raise RuntimeError('SMS_API_KEY environment variable is not set')
        _client = KavenegarAPI(api_key)
    return _client
