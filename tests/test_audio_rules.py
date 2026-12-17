import os

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "test")
os.environ.setdefault("AURA_S3_SECRET_KEY", "test")
os.environ.setdefault("AURA_S3_ENDPOINT", "http://localhost:9000")
os.environ.setdefault("AURA_S3_BUCKET", "test")
os.environ.setdefault("AURA_SPACE_ID", "00000000-0000-0000-0000-000000000001")

import json as _json
from types import SimpleNamespace

import pytest

import api.audio_ai as audio_ai
from api.audio_ai import classify_with_rules


def test_meditation_keyword():
    r = classify_with_rules(
        metadata={"display_name": "Méditation guidée respiration.mp3"},
        quality={"ok": True, "duration_s": 900, "tags": {}, "technical_score": 80},
    )
    assert r["suggested_category"] == "meditation"
    # Calibrated rules formula (0.35 + strength/40 + margin/20): two filename
    # keywords give 0.55. The category is the contract; confidence documents
    # the calibration, so this asserts the current value, not an old one.
    assert r["confidence"] >= 0.55
    assert "rules" == r["provider"]


def test_podcast_keyword():
    r = classify_with_rules(
        metadata={"display_name": "Podcast interview épisode 12.mp3"},
        quality={"ok": True, "duration_s": 2400, "tags": {}, "technical_score": 80},
    )
    assert r["suggested_category"] == "podcast"
    assert r["confidence"] >= 0.60


def test_genre_tag_weighted():
    r = classify_with_rules(
        metadata={"display_name": "session 01.mp3"},
        quality={"ok": True, "duration_s": 1200, "tags": {"genre": "Meditation"}, "technical_score": 80},
    )
    assert r["suggested_category"] == "meditation"
    assert "genre:" in r["reason"]


def test_unknown_low_confidence():
    r = classify_with_rules(
        metadata={"display_name": "audio_001.mp3"},
        quality={"ok": True, "duration_s": 120, "tags": {}, "technical_score": 70},
    )
    assert r["suggested_category"] == "autre"
    assert r["confidence"] < 0.60


# --- m2 except-narrowing regressions: unexpected errors must propagate ---
# The narrowed sites catch only the proven conversion/JSON errors
# (ValueError for json.loads on str; TypeError/ValueError/OverflowError for
# float()/int() on JSON-derived values). A RuntimeError raised by the
# underlying call is unexpected and must no longer be swallowed.


class _BadFloat:
    def __float__(self):
        raise RuntimeError("unexpected float failure")


def _fake_run_ok(monkeypatch):
    monkeypatch.setattr(
        audio_ai, "_run",
        lambda cmd, timeout=60: SimpleNamespace(
            returncode=0, stdout=b"{}", stderr=b""
        ),
    )


def test_probe_quality_unexpected_json_error_propagates(monkeypatch):
    _fake_run_ok(monkeypatch)

    def boom(_text):
        raise RuntimeError("unexpected json failure")

    monkeypatch.setattr(audio_ai.json, "loads", boom)
    with pytest.raises(RuntimeError, match="unexpected json failure"):
        audio_ai.probe_quality("x.mp3")


@pytest.mark.parametrize(
    "payload",
    [
        {"format": {"duration": _BadFloat()}, "streams": []},
        {"format": {"duration": "1", "bit_rate": _BadFloat()}, "streams": []},
        {
            "format": {},
            "streams": [{"codec_type": "audio", "sample_rate": _BadFloat()}],
        },
        {"format": {"size": _BadFloat()}, "streams": []},
    ],
)
def test_probe_quality_unexpected_conversion_error_propagates(monkeypatch, payload):
    _fake_run_ok(monkeypatch)
    monkeypatch.setattr(audio_ai.json, "loads", lambda _text: payload)
    with pytest.raises(RuntimeError, match="unexpected float failure"):
        audio_ai.probe_quality("x.mp3")


def test_normalize_result_unexpected_confidence_error_propagates():
    with pytest.raises(RuntimeError, match="unexpected float failure"):
        audio_ai._normalize_result(
            {"confiance": _BadFloat()}, provider="p", model="m", quality={}
        )


def test_gemini_generate_unexpected_json_error_skips_fenced_fallback(monkeypatch):
    monkeypatch.setattr(audio_ai.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr("time.sleep", lambda _s: None)
    real_loads = _json.loads
    response_body = _json.dumps(
        {"candidates": [{"content": {"parts": [{"text": "not json"}]}}]}
    ).encode()

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return response_body

    calls = {"urlopen": 0, "loads": 0}

    def fake_urlopen(req, timeout=None):
        calls["urlopen"] += 1
        return _Resp()

    def fake_loads(text):
        calls["loads"] += 1
        if calls["loads"] % 2 == 1:
            return real_loads(text)
        raise RuntimeError("unexpected json failure")

    monkeypatch.setattr(audio_ai.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(audio_ai.json, "loads", fake_loads)
    with pytest.raises(RuntimeError, match="unexpected json failure"):
        audio_ai._gemini_generate({}, "test-model")
    # 3 attempts x (response parse + inner parse). The fenced fallback
    # would have added a third loads call per attempt if the inner
    # except still swallowed RuntimeError.
    assert calls["urlopen"] == 3
    assert calls["loads"] == 6
