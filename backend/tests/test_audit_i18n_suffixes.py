"""Repeated flow prompts carry English decorations; they must be localized with the core reply."""
import pytest

from app.services.chat.i18n_catalog import CANCEL_HINT_EN, CLOSING_EN, localize_reply

CORE = "Sure — what start date should I use? (YYYY-MM-DD works great.)"


@pytest.mark.parametrize("lang", ["hi", "es", "fr", "de", "mr", "ta"])
def test_cancel_hint_and_closing_are_translated(lang):
    out = localize_reply(CORE + CANCEL_HINT_EN + CLOSING_EN, lang)
    assert "Sure" not in out
    assert "cancel any time" not in out
    assert "Let me know" not in out
    assert out != CORE


@pytest.mark.parametrize("lang", ["es", "fr", "de"])
def test_core_alone_still_translates(lang):
    assert "Sure" not in localize_reply(CORE, lang)


def test_english_is_untouched():
    text = CORE + CANCEL_HINT_EN
    assert localize_reply(text, "en") == text
