"""Tests for shared GUI style accessibility constraints."""

import importlib.util
from pathlib import Path

_MODULE_PATH = Path(__file__).resolve().parents[3] / "src" / "gui" / "common" / "styles.py"
_spec = importlib.util.spec_from_file_location("rfu_styles", _MODULE_PATH)
assert _spec is not None and _spec.loader is not None
_styles = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_styles)

Theme = _styles.Theme
contrast_ratio = _styles.contrast_ratio
get_theme_tokens = _styles.get_theme_tokens
validate_theme_contrast = _styles.validate_theme_contrast


def test_contrast_ratio_black_white_reference_value() -> None:
    """WCAG reference pair should be maximal contrast."""

    assert contrast_ratio("#000000", "#FFFFFF") == 21.0


def test_light_theme_required_pairs_meet_wcag_aa() -> None:
    """Ensure default light token pairs satisfy AA 4.5:1 for normal text."""

    failures = validate_theme_contrast(Theme.LIGHT, min_ratio=4.5)
    assert failures == []


def test_dark_theme_required_pairs_meet_wcag_aa() -> None:
    """Ensure default dark token pairs satisfy AA 4.5:1 for normal text."""

    failures = validate_theme_contrast(Theme.DARK, min_ratio=4.5)
    assert failures == []


def test_primary_token_has_readable_foreground() -> None:
    """Validate direct primary button text readability in both themes."""

    for theme in (Theme.LIGHT, Theme.DARK):
        tokens = get_theme_tokens(theme)
        ratio = contrast_ratio(tokens["text_on_primary"], tokens["primary"])
        assert ratio >= 4.5
