from django.conf import settings
from django.core.checks import Error, register


@register()
def check_sms_provider(app_configs, **kwargs):
    from apps.notifications.providers import SMS_PROVIDERS

    name = getattr(settings, "SMS_PROVIDER", "smsgate").strip().lower()
    if name in SMS_PROVIDERS:
        return []
    return [
        Error(
            f"Unknown SMS_PROVIDER {name!r}.",
            hint=f"Choose one of: {', '.join(sorted(SMS_PROVIDERS))}.",
            id="notifications.E001",
        )
    ]
