from __future__ import annotations

import random
import time

from audiobook.audio_fingerprint import (
    FRAMES_PER_SECOND,
    compare_fingerprints,
    compare_window,
    compute_fingerprint,
    decode_fingerprint,
    describe_match,
    duration_within_tolerance,
    encode_fingerprint,
    fpcalc_available,
    parse_fpcalc_output,
    window_specs,
)


def _random_fp(rng: random.Random, length: int = 323) -> list[int]:
    return [rng.getrandbits(32) for _ in range(length)]


def _reencode(values: list[int], rng: random.Random, bit_error_rate: float = 0.08) -> list[int]:
    """Simulate a re-encode: a few bits flip in each sub-fingerprint."""
    result = []
    for value in values:
        flipped = value
        for bit in range(32):
            if rng.random() < bit_error_rate:
                flipped ^= 1 << bit
        result.append(flipped & 0xFFFFFFFF)
    return result


def test_encode_decode_roundtrip():
    values = [0, 1, 0xFFFFFFFF, 123456789]
    assert decode_fingerprint(encode_fingerprint(values)) == values


def test_parse_fpcalc_output_handles_unsigned_and_duration():
    values, duration = parse_fpcalc_output("DURATION=3600\nFINGERPRINT=1,2,-1,4294967295\n")
    assert values == [1, 2, 0xFFFFFFFF, 0xFFFFFFFF]
    assert duration == 3600


def test_window_specs_for_short_and_long_books():
    assert window_specs(None) == [("start", 0)]
    assert window_specs(60) == [("start", 0)]
    assert window_specs(600) == [("start", 0), ("middle", 240), ("end", 480)]


def test_identical_fingerprints_match_perfectly():
    rng = random.Random(1)
    fp = _random_fp(rng)
    result = compare_window(fp, fp)
    assert result["score"] == 1.0
    assert result["similarity"] == 1.0
    assert result["shift_seconds"] == 0.0


def test_reencoded_fingerprint_still_matches():
    rng = random.Random(2)
    fp = _random_fp(rng)
    result = compare_window(fp, _reencode(fp, rng))
    assert result["score"] >= 0.9
    assert result["similarity"] > 0.85


def test_three_seconds_of_leading_silence_is_absorbed_by_shift_search():
    rng = random.Random(3)
    fp = _random_fp(rng)
    shift = round(3 * FRAMES_PER_SECOND)
    shifted = [rng.getrandbits(32) for _ in range(shift)] + fp
    result = compare_window(fp, shifted)
    assert result["score"] >= 0.9
    assert abs(result["shift_seconds"] - shift / FRAMES_PER_SECOND) < 0.5


def test_different_chapters_are_not_confused():
    rng = random.Random(4)
    first = _random_fp(rng)
    second = _random_fp(rng)
    assert compare_window(first, second)["score"] < 0.3


def test_three_window_aggregate_requires_two_matching_windows():
    rng = random.Random(5)
    base = {name: _random_fp(rng) for name in ("start", "middle", "end")}
    same = {name: _reencode(values, rng) for name, values in base.items()}
    match = compare_fingerprints(base, same)
    assert match["level"] == "certain"
    assert match["matched_windows"] >= 2
    assert match["score"] >= 0.9
    assert "identique" in describe_match(match)

    other = {name: _random_fp(rng) for name in ("start", "middle", "end")}
    different = compare_fingerprints(base, other)
    assert different["score"] < 0.3
    assert different["level"] is None


def test_missing_fpcalc_disables_feature_without_raising(tmp_path):
    audio = tmp_path / "livre.mp3"
    audio.write_bytes(b"not really audio")
    assert fpcalc_available("fpcalc-inexistant") is False
    assert compute_fingerprint(audio, command="fpcalc-inexistant") is None


def test_duration_preselection():
    assert duration_within_tolerance(600_000, 612_000)
    assert not duration_within_tolerance(600_000, 700_000)
    assert not duration_within_tolerance(None, 600_000)


def test_comparison_of_1000_candidates_stays_under_two_seconds():
    rng = random.Random(6)
    base = {name: _random_fp(rng) for name in ("start", "middle", "end")}
    candidates = [
        {name: _random_fp(rng) for name in ("start", "middle", "end")}
        for _ in range(1000)
    ]
    started = time.perf_counter()
    for candidate in candidates:
        compare_fingerprints(base, candidate)
    elapsed = time.perf_counter() - started
    assert elapsed < 2.0, f"1000 comparisons took {elapsed:.2f}s"
