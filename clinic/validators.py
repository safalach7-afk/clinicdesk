import re

from django.core.exceptions import ValidationError

# [0-9], not \d: \d would also accept digits of other alphabets.
PHONE_PATTERN = re.compile(r"\A9[78][0-9]{8}\Z")

PHONE_ERROR = "Enter a Nepali mobile number: 10 digits starting with 97 or 98."


def normalise_phone(value):
    """Return a phone number as exactly 10 digits, or raise ValidationError.

    Accepted: "+977 984-1234567", "9841234567", "984 123 4567".
    Only spaces and hyphens are allowed as separators.
    """
    if not isinstance(value, str):
        raise ValidationError(PHONE_ERROR, code="invalid_phone")

    text = value.strip()
    if text.startswith("+977"):
        text = text[4:]
    text = text.replace(" ", "").replace("-", "")

    if not PHONE_PATTERN.fullmatch(text):
        raise ValidationError(PHONE_ERROR, code="invalid_phone")
    return text
