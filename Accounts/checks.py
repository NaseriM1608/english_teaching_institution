"""Startup validation: surface missing external-API keys via `manage.py check`
instead of only discovering them when a request fails at runtime.
"""
import os

from django.core.checks import Warning, register


@register()
def api_keys_present(app_configs, **kwargs):
    warnings = []
    for key, feature in (
        ('SMS_API_KEY', 'OTP / SMS delivery'),
        ('OPENAI_API_KEY', 'AI writing evaluation'),
    ):
        if not os.getenv(key):
            warnings.append(
                Warning(
                    f'{key} is not set — {feature} will fail at runtime.',
                    hint=f'Add {key} to your .env file (see .env.example).',
                    id=f'accounts.W_{key.lower()}',
                )
            )
    return warnings
