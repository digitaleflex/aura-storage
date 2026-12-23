"""Object lifecycle rules: expiration, transitions, and automated actions.

Defines rules for object lifecycle management: auto-expire after N days,
transition to cold storage, auto-delete after retention period, etc.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass
class LifecycleRule:
    """A single lifecycle rule applied to objects matching a prefix."""
    id: str
    name: str
    prefix: str = ""  # empty = all objects
    enabled: bool = True
    # Actions
    expire_after_days: int | None = None  # auto-expire (soft-delete) after N days
    delete_after_days: int | None = None  # permanent delete after N days in trash
    transition_to_cold_after_days: int | None = None  # move to cold storage
    # Conditions
    min_size_bytes: int = 0
    max_size_bytes: int = 0  # 0 = no limit
    content_types: list[str] = field(default_factory=list)  # empty = all
    tags: dict[str, str] = field(default_factory=dict)

    def matches(self, obj: dict) -> bool:
        """Check if an object matches this rule."""
        if not self.enabled:
            return False
        key = obj.get("object_key", "")
        if self.prefix and not key.startswith(self.prefix):
            return False
        size = obj.get("size_bytes", 0)
        if self.min_size_bytes and size < self.min_size_bytes:
            return False
        if self.max_size_bytes and size > self.max_size_bytes:
            return False
        if self.content_types:
            ct = obj.get("content_type", "")
            if ct not in self.content_types:
                return False
        # Check tags
        obj_tags = obj.get("tags", {})
        return all(obj_tags.get(k) == v for k, v in self.tags.items())

    def evaluate(self, obj: dict, now: int | None = None) -> list[str]:
        """Evaluate which actions should be taken for an object.

        Returns a list of action names to execute.
        """
        if not self.matches(obj):
            return []
        if now is None:
            now = int(time.time())
        created_at = obj.get("created_at", 0)
        age_days = (now - created_at) / 86400
        actions = []
        if (
            self.expire_after_days is not None
            and age_days >= self.expire_after_days
            and obj.get("status") == "ready"
        ):
            actions.append("expire")
        if (
            self.delete_after_days is not None
            and age_days >= self.delete_after_days
            and obj.get("status") in ("deleted", "expired")
        ):
            actions.append("purge")
        if (
            self.transition_to_cold_after_days is not None
            and age_days >= self.transition_to_cold_after_days
            and obj.get("storage_class") != "cold"
        ):
            actions.append("transition_cold")
        return actions


class LifecycleRuleSet:
    """A set of lifecycle rules for a space or tenant."""

    def __init__(self, rules: list[LifecycleRule] | None = None):
        self.rules = rules or []

    def add_rule(self, rule: LifecycleRule) -> None:
        self.rules.append(rule)

    def remove_rule(self, rule_id: str) -> None:
        self.rules = [r for r in self.rules if r.id != rule_id]

    def get_rule(self, rule_id: str) -> LifecycleRule | None:
        for r in self.rules:
            if r.id == rule_id:
                return r
        return None

    def evaluate_object(self, obj: dict, now: int | None = None) -> list[str]:
        """Evaluate all rules for an object, return unique actions."""
        actions = set()
        for rule in self.rules:
            actions.update(rule.evaluate(obj, now))
        return sorted(actions)

    def evaluate_batch(self, objects: list[dict], now: int | None = None) -> dict[str, list[str]]:
        """Evaluate all rules for a batch of objects.

        Returns {object_id: [actions]}.
        """
        result = {}
        for obj in objects:
            oid = obj.get("id", "")
            actions = self.evaluate_object(obj, now)
            if actions:
                result[oid] = actions
        return result