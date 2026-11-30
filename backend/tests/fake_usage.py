"""Almacén de uso en memoria para los tests unitarios (HU-41)."""

from __future__ import annotations


class FakeUsageStore:
    def __init__(self, fail: bool = False) -> None:
        self.events: list[tuple[str | None, dict]] = []
        self.chats: list[dict] = []
        self.purges: list[int] = []
        self.fail = fail

    def insert_usage_events(self, session_id, events):
        if self.fail:
            raise RuntimeError("base caída")
        self.events.extend((session_id, e) for e in events)

    def insert_chat_log(self, row):
        if self.fail:
            raise RuntimeError("base caída")
        self.chats.append(row)

    def purge_usage_texts(self, days):
        self.purges.append(days)
        return 0
