"""Exercise EXIF conversions through the current metadata module."""
import pytest

from src.tools.metadata.image_metadata.image_metadata_logic import (
    format_exif_value,
    parse_exif_value,
)


@pytest.mark.parametrize("value, expected", [
    (b"Test String", "Test String"), ((100, 1), "100"),
    ((1, 125), "1/125"), (100, "100"), (b"\xff", "ff (bytes)"),
])
def test_display_exif_value(value, expected):
    assert format_exif_value(value) == expected


@pytest.mark.parametrize("text, original, expected", [
    ("Test String", "", "Test String"), ("100/1", (1, 1), (100, 1)),
    ("100", 0, 100), ("hello", b"", b"hello"),
])
def test_parse_exif_value(text, original, expected):
    assert parse_exif_value(text, original, None) == expected


def test_reject_invalid_rational():
    with pytest.raises(ValueError):
        parse_exif_value("1/0", (1, 1), None)
