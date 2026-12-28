"""Shared observations for the Report AI funnel."""

from __future__ import annotations

from collections import Counter
import json
import os
import re
import time

from redis.exceptions import RedisError, WatchError


KEY_PREFIX = "vetmanager:report-ai-funnel:v2"
COUNTERS_KEY = KEY_PREFIX + ":counters"
HOUR_SECONDS = 3600
RETENTION_SECONDS = 7 * 24 * HOUR_SECONDS
DELIVERY_GRACE_SECONDS = 2
OBSERVATIONS = ("ready", "preview_read", "saved", "save_intent", "save_access_denied")
EVENTS = (*OBSERVATIONS, "ready_without_confirmed_save_1h", "saved_after_ready_1h")
OUTCOMES = ("saved", "save_not_confirmed")
JOB_DIGEST = re.compile(r"[a-f0-9]{64}")


def observation_time() -> int:
    return int(time.time())


class ReportAiFunnel:
    def __init__(self, client, epoch: int) -> None:
        self._redis = client
        self._epoch = epoch
        self._state_prefix = KEY_PREFIX + ":job:"
        self._due_key = f"{KEY_PREFIX}:{epoch}:due"

    @classmethod
    def configured(cls, client) -> ReportAiFunnel | None:
        epoch = os.environ.get("REPORT_AI_FUNNEL_EPOCH", "").strip()
        if not re.fullmatch(r"[1-9][0-9]{0,11}", epoch):
            return None
        return cls(client, int(epoch))

    def _now(self) -> int:
        return int(self._redis.time()[0])

    def active(self) -> bool:
        return self._now() >= self._epoch

    def observe(
        self, digest: str, facts: set[str], *, now: int | None = None, observed_at: int | None = None,
    ) -> None:
        if not JOB_DIGEST.fullmatch(digest) or not facts or not facts.issubset(OBSERVATIONS):
            raise ValueError("Invalid Report AI funnel observation")
        self._update(digest, facts, now, observed_at)

    def settle_due(self, *, now: int | None = None) -> None:
        observed_at = self._now() if now is None else now
        if observed_at < self._epoch:
            return
        for digest in self._redis.zrangebyscore(self._due_key, "-inf", f"({observed_at}", start=0, num=100):
            self._update(digest, set(), now, None)

    def _update(self, digest: str, facts: set[str], now: int | None, observed_at: int | None) -> None:
        state_key = self._state_prefix + digest
        for _ in range(20):
            try:
                with self._redis.pipeline() as pipe:
                    pipe.watch(state_key)
                    delivered_at = self._now() if now is None else now
                    event_at = delivered_at if observed_at is None else observed_at
                    if delivered_at < self._epoch or event_at < self._epoch:
                        return
                    if delivered_at - event_at > DELIVERY_GRACE_SECONDS:
                        raise RedisError("Report AI funnel observation expired before delivery")
                    raw = pipe.get(state_key)
                    if raw is None and not facts:
                        pipe.multi()
                        pipe.zrem(self._due_key, digest)
                        pipe.execute()
                        return
                    state = json.loads(raw) if raw is not None else {"epoch": self._epoch}
                    if state["epoch"] > self._epoch:
                        return
                    if state["epoch"] < self._epoch:
                        if "ready" in state:
                            state["ready_closed"] = True
                        if "save_intent" in state:
                            state["intent_closed"] = True
                        state["epoch"] = self._epoch
                    added = facts.difference(state)
                    deltas = Counter({f"event:{fact}": 1 for fact in added})
                    for fact in facts:
                        state[fact] = min(state.get(fact, event_at), event_at)

                    if "ready" in added:
                        state["ready_epoch"] = self._epoch
                    deadlines = self._settle_windows(state, delivered_at, deltas)
                    ready_at = state.get("ready")
                    saved_at = state.get("saved")
                    if ("ready_closed" in state and "late_save_counted" not in state
                            and state.get("ready_epoch") == self._epoch
                            and ready_at is not None and saved_at is not None
                            and saved_at > ready_at + HOUR_SECONDS):
                        deltas["event:saved_after_ready_1h"] = 1
                        state["late_save_counted"] = True

                    pipe.multi()
                    encoded = json.dumps(state, separators=(",", ":"), sort_keys=True)
                    if facts:
                        pipe.set(state_key, encoded, ex=RETENTION_SECONDS)
                    else:
                        pipe.set(state_key, encoded, keepttl=True)
                    if deadlines:
                        pipe.zadd(self._due_key, {digest: min(deadlines)})
                        pipe.expire(self._due_key, RETENTION_SECONDS)
                    else:
                        pipe.zrem(self._due_key, digest)
                    if facts:
                        pipe.zremrangebyscore(
                            self._due_key, "-inf", delivered_at - RETENTION_SECONDS + HOUR_SECONDS + DELIVERY_GRACE_SECONDS,
                        )
                    for counter, delta in deltas.items():
                        pipe.hincrby(COUNTERS_KEY, counter, delta)
                    pipe.execute()
                    return
            except WatchError:
                continue
        raise RedisError("Report AI funnel contention")

    @staticmethod
    def _settle_windows(state: dict, now: int, deltas: Counter) -> list[int]:
        deadlines = []
        saved_at = state.get("saved")
        ready_at = state.get("ready")
        if ready_at is not None and "ready_closed" not in state:
            deadline = ready_at + HOUR_SECONDS
            settle_at = deadline + DELIVERY_GRACE_SECONDS
            if now > settle_at:
                if saved_at is None or saved_at > deadline:
                    deltas["event:ready_without_confirmed_save_1h"] = 1
                state["ready_closed"] = True
            else:
                deadlines.append(settle_at)
        intent_at = state.get("save_intent")
        if intent_at is not None and "intent_closed" not in state:
            deadline = intent_at + HOUR_SECONDS
            settle_at = deadline + DELIVERY_GRACE_SECONDS
            if now > settle_at:
                saved = saved_at is not None and intent_at <= saved_at <= deadline
                outcome = "saved" if saved else "save_not_confirmed"
                deltas[f"outcome:{outcome}"] = 1
                state["intent_closed"] = True
            else:
                deadlines.append(settle_at)
        return deadlines

    def snapshot(self) -> tuple[dict[str, int], dict[str, int]]:
        counters = self._redis.hgetall(COUNTERS_KEY)
        return (
            {event: int(counters.get(f"event:{event}", 0)) for event in EVENTS},
            {outcome: int(counters.get(f"outcome:{outcome}", 0)) for outcome in OUTCOMES},
        )
