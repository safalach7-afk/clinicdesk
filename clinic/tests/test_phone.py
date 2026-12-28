import pytest
from django.core.exceptions import ValidationError

from clinic.validators import PHONE_PATTERN, normalise_phone


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("+977 984-1234567", "9841234567"),
        ("9841234567", "9841234567"),
        ("984 123 4567", "9841234567"),
        ("+9779841234567", "9841234567"),
        ("  9741234567  ", "9741234567"),
        ("974-123-4567", "9741234567"),
    ],
)
def test_good_phone_numbers_are_normalised(raw, expected):
    assert normalise_phone(raw) == expected


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "   ",
        "984123456",  # 9 digits
        "98412345678",  # 11 digits
        "9641234567",  # starts with 96
        "984abc4567",  # letters
        "+91 9841234567",  # another country
        "984.123.4567",  # dots are not allowed
        "+977 0841234567",  # does not start with 97 or 98
        "٩٨٤١٢٣٤٥٦٧",  # digits from another alphabet
        None,
        9841234567,  # a number, not text
    ],
)
def test_bad_phone_numbers_are_refused(bad):
    with pytest.raises(ValidationError):
        normalise_phone(bad)


def test_phone_pattern_is_anchored_at_both_ends():
    # search() finds a match anywhere, so only real anchors can make these None.
    assert PHONE_PATTERN.search("x9841234567") is None
    assert PHONE_PATTERN.search("9841234567x") is None
    assert PHONE_PATTERN.search("98412345678") is None
    assert PHONE_PATTERN.search("9841234567\n") is None
    assert PHONE_PATTERN.search("9841234567") is not None
