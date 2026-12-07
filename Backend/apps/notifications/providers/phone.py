import re

from apps.notifications.providers.base import InvalidRecipient

_SEPARATORS = re.compile(r"[\s\-().]")
# Philippine mobile: 9XX XXX XXXX, written as 09.., 9.., 639.. or +639..
_PH_MOBILE = re.compile(r"(?:\+?63|0)?(9\d{9})")


def normalize_ph_mobile(raw: str) -> str:
    """Return +639XXXXXXXXX or raise InvalidRecipient."""
    cleaned = _SEPARATORS.sub("", raw)
    match = _PH_MOBILE.fullmatch(cleaned)
    if match is None:
        raise InvalidRecipient("Not a valid Philippine mobile number.")
    return f"+63{match[1]}"
