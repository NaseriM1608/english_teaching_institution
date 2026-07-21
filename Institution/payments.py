"""Pluggable payment gateway.

`get_gateway()` returns a Zarinpal gateway when ZARINPAL_MERCHANT_ID is set,
otherwise a mock gateway that auto-confirms (dev/CI). Both share the same tiny
interface so views never branch on the provider:

    gateway.start(payment, callback_url) -> str   # URL to send the user to
    gateway.verify(payment, request)     -> bool  # confirm & stamp ref_id
"""
import logging
import uuid

import httpx
from django.conf import settings

logger = logging.getLogger(__name__)


class MockGateway:
    """Dev/CI gateway: the "gateway page" is our own callback with Status=OK,
    so the whole flow can be exercised without any external service."""
    name = 'mock'

    def start(self, payment, callback_url):
        payment.gateway = self.name
        payment.authority = 'MOCK-' + uuid.uuid4().hex[:12]
        payment.save(update_fields=['gateway', 'authority'])
        sep = '&' if '?' in callback_url else '?'
        return f"{callback_url}{sep}Authority={payment.authority}&Status=OK"

    def verify(self, payment, request):
        if request.GET.get('Status') == 'OK' and request.GET.get('Authority') == payment.authority:
            payment.ref_id = 'MOCKREF-' + uuid.uuid4().hex[:10]
            return True
        return False


class ZarinpalGateway:
    """Real Zarinpal gateway. Toman amounts are converted to Rial for the API."""
    name = 'zarinpal'

    def __init__(self, merchant_id, sandbox=True):
        self.merchant_id = merchant_id
        base = 'https://sandbox.zarinpal.com' if sandbox else 'https://payment.zarinpal.com'
        self.request_url = f'{base}/pg/v4/payment/request.json'
        self.verify_url = f'{base}/pg/v4/payment/verify.json'
        self.startpay_url = f'{base}/pg/StartPay/'

    def start(self, payment, callback_url):
        payment.gateway = self.name
        resp = httpx.post(self.request_url, json={
            'merchant_id': self.merchant_id,
            'amount': payment.amount * 10,  # Toman -> Rial
            'callback_url': callback_url,
            'description': f'Tuition #{payment.id}',
        }, timeout=20)
        data = resp.json().get('data', {})
        authority = data.get('authority')
        if not authority:
            raise RuntimeError(f'Zarinpal request failed: {resp.text}')
        payment.authority = authority
        payment.save(update_fields=['gateway', 'authority'])
        return f'{self.startpay_url}{authority}'

    def verify(self, payment, request):
        if request.GET.get('Status') != 'OK':
            return False
        resp = httpx.post(self.verify_url, json={
            'merchant_id': self.merchant_id,
            'amount': payment.amount * 10,
            'authority': payment.authority,
        }, timeout=20)
        data = resp.json().get('data', {})
        if data.get('code') in (100, 101):  # 100 = ok, 101 = already verified
            payment.ref_id = str(data.get('ref_id', ''))
            return True
        return False


def get_gateway():
    merchant = getattr(settings, 'ZARINPAL_MERCHANT_ID', '')
    if merchant:
        return ZarinpalGateway(merchant, sandbox=getattr(settings, 'ZARINPAL_SANDBOX', True))
    return MockGateway()
