"""Smoke tests: the Streamlit page renders completely and handles a question."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.agent import langchain_agent

_APP = str(Path(__file__).parent.parent / "app" / "streamlit_app.py")


@pytest.fixture(autouse=True)
def no_background_loading(monkeypatch):
    monkeypatch.setattr(langchain_agent, "warm_up", lambda: None)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def test_page_renders_to_the_end_without_a_key():
    app = AppTest.from_file(_APP, default_timeout=60).run()
    assert not app.exception
    labels = [metric.label for metric in app.metric]
    assert "Drawdown peak date" in labels
    assert "Drawdown trough date" in labels
    assert "Drawdown recovery date" in labels
    assert any("does not provide investment advice" in c.value for c in app.caption)


def test_advice_question_is_refused_in_the_page(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    app = AppTest.from_file(_APP, default_timeout=60).run()
    question = next(t for t in app.text_input if "volatility" in t.placeholder)
    question.set_value("Should I buy this stock?").run()
    next(b for b in app.button if b.label == "Run agent").click().run()
    assert not app.exception
    shown = " ".join(e.value for e in [*app.markdown, *app.info, *app.warning])
    assert "I cannot provide direct investment advice" in shown
    assert "Out of scope: investment advice, blocked by design" in shown
