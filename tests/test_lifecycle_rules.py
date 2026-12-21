"""Tests for object lifecycle rules."""
from __future__ import annotations

import time

from api.lifecycle_rules import LifecycleRule, LifecycleRuleSet


def test_rule_matches_prefix():
    rule = LifecycleRule(id="r1", name="expire-old", prefix="tmp/", expire_after_days=30)
    assert rule.matches({"object_key": "tmp/file.txt", "status": "ready", "created_at": 0})
    assert not rule.matches({"object_key": "prod/file.txt", "status": "ready", "created_at": 0})


def test_rule_matches_content_type():
    rule = LifecycleRule(id="r1", name="expire-logs", prefix="", expire_after_days=7, content_types=["text/plain"])
    assert rule.matches({"object_key": "log.txt", "content_type": "text/plain", "status": "ready", "created_at": 0})
    assert not rule.matches({"object_key": "img.png", "content_type": "image/png", "status": "ready", "created_at": 0})


def test_rule_disabled():
    rule = LifecycleRule(id="r1", name="disabled", prefix="", expire_after_days=1, enabled=False)
    assert not rule.matches({"object_key": "file.txt", "status": "ready", "created_at": 0})


def test_evaluate_expire():
    now = 100 * 86400  # 100 days
    rule = LifecycleRule(id="r1", name="expire", prefix="", expire_after_days=30)
    obj = {"id": "o1", "object_key": "file.txt", "status": "ready", "created_at": 0}
    actions = rule.evaluate(obj, now=now)
    assert "expire" in actions


def test_evaluate_no_expire_yet():
    now = 10 * 86400  # 10 days
    rule = LifecycleRule(id="r1", name="expire", prefix="", expire_after_days=30)
    obj = {"id": "o1", "object_key": "file.txt", "status": "ready", "created_at": 0}
    actions = rule.evaluate(obj, now=now)
    assert "expire" not in actions


def test_evaluate_purge():
    now = 40 * 86400
    rule = LifecycleRule(id="r1", name="purge", prefix="", delete_after_days=30)
    obj = {"id": "o1", "object_key": "file.txt", "status": "deleted", "created_at": 0}
    actions = rule.evaluate(obj, now=now)
    assert "purge" in actions


def test_evaluate_transition_cold():
    now = 90 * 86400
    rule = LifecycleRule(id="r1", name="cold", prefix="", transition_to_cold_after_days=60)
    obj = {"id": "o1", "object_key": "file.txt", "status": "ready", "created_at": 0, "storage_class": "hot"}
    actions = rule.evaluate(obj, now=now)
    assert "transition_cold" in actions


def test_rule_set_evaluate_object():
    now = 100 * 86400
    rule1 = LifecycleRule(id="r1", name="expire", prefix="tmp/", expire_after_days=30)
    rule2 = LifecycleRule(id="r2", name="cold", prefix="", transition_to_cold_after_days=60)
    ruleset = LifecycleRuleSet([rule1, rule2])
    obj = {"id": "o1", "object_key": "tmp/file.txt", "status": "ready", "created_at": 0, "storage_class": "hot"}
    actions = ruleset.evaluate_object(obj, now=now)
    assert "expire" in actions
    assert "transition_cold" in actions


def test_rule_set_evaluate_batch():
    now = 100 * 86400
    rule = LifecycleRule(id="r1", name="expire", prefix="", expire_after_days=30)
    ruleset = LifecycleRuleSet([rule])
    objects = [
        {"id": "o1", "object_key": "a.txt", "status": "ready", "created_at": 0},
        {"id": "o2", "object_key": "b.txt", "status": "ready", "created_at": 99 * 86400},
    ]
    result = ruleset.evaluate_batch(objects, now=now)
    assert "o1" in result
    assert "o2" not in result


def test_add_remove_rule():
    ruleset = LifecycleRuleSet()
    rule = LifecycleRule(id="r1", name="test", prefix="")
    ruleset.add_rule(rule)
    assert ruleset.get_rule("r1") is not None
    ruleset.remove_rule("r1")
    assert ruleset.get_rule("r1") is None