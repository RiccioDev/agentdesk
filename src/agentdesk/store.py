"""Persistencia: rascunhos, envios e auditoria.

Duas implementacoes: memoria (testes e demo) e SQLite (producao). A interface
`Store` e o que o motor conhece, por isso trocar de base de dados nao toca no
resto do codigo.
"""

from __future__ import annotations

import functools
import json
import sqlite3
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Any, Protocol

from .models import Draft, DraftStatus


class Store(Protocol):
    def save_draft(self, draft: Draft) -> None: ...
    def get_draft(self, draft_id: str) -> Draft: ...
    def update_draft(self, draft: Draft) -> None: ...
    def list_drafts(self, status: DraftStatus | None = None) -> list[Draft]: ...
    def already_sent(self, milestone_key: str) -> bool: ...
    def mark_sent(self, draft: Draft, *, at: datetime, provider_id: str | None) -> None: ...
    def last_contact_at(self, contact_id: str) -> datetime | None: ...
    def last_inbound_at(self, contact_id: str) -> datetime | None: ...
    def sent_this_month(self, contact_id: str, year: int, month: int) -> int: ...
    def sent_count_on(self, day: date) -> int: ...
    def has_event(self, contact_id: str, kind: str) -> bool: ...
    def record_event(self, contact_id: str, kind: str, at: datetime, payload: dict) -> None: ...
    def events(self, contact_id: str | None = None) -> list[dict[str, Any]]: ...


class InMemoryStore:
    """Store de processo unico. Suficiente para testes, demo e prototipos."""

    def __init__(self) -> None:
        self._drafts: dict[str, Draft] = {}
        self._sends: dict[str, dict[str, Any]] = {}
        self._events: list[dict[str, Any]] = []

    def save_draft(self, draft: Draft) -> None:
        self._drafts[draft.id] = draft

    def get_draft(self, draft_id: str) -> Draft:
        if draft_id not in self._drafts:
            raise KeyError(f"rascunho inexistente: {draft_id}")
        return self._drafts[draft_id]

    def update_draft(self, draft: Draft) -> None:
        self._drafts[draft.id] = draft

    def list_drafts(self, status: DraftStatus | None = None) -> list[Draft]:
        drafts = list(self._drafts.values())
        if status is not None:
            drafts = [d for d in drafts if d.status is status]
        return sorted(drafts, key=lambda d: (d.created_at is not None, d.created_at))

    def already_sent(self, milestone_key: str) -> bool:
        return milestone_key in self._sends

    def mark_sent(self, draft: Draft, *, at: datetime, provider_id: str | None) -> None:
        self._sends[draft.milestone_key] = {
            "contact_id": draft.contact_id,
            "draft_id": draft.id,
            "at": at,
            "provider_id": provider_id,
        }

    def last_contact_at(self, contact_id: str) -> datetime | None:
        out = [s["at"] for s in self._sends.values() if s["contact_id"] == contact_id]
        inbound = self.last_inbound_at(contact_id)
        if inbound:
            out.append(inbound)
        return max(out) if out else None

    def last_inbound_at(self, contact_id: str) -> datetime | None:
        inbound = [
            e["at"]
            for e in self._events
            if e["contact_id"] == contact_id and e["kind"] == "inbound"
        ]
        return max(inbound) if inbound else None

    def sent_this_month(self, contact_id: str, year: int, month: int) -> int:
        return sum(
            1
            for s in self._sends.values()
            if s["contact_id"] == contact_id
            and s["at"].year == year
            and s["at"].month == month
        )

    def sent_count_on(self, day: date) -> int:
        return sum(1 for s in self._sends.values() if s["at"].date() == day)

    def has_event(self, contact_id: str, kind: str) -> bool:
        return any(e["contact_id"] == contact_id and e["kind"] == kind for e in self._events)

    def record_event(self, contact_id: str, kind: str, at: datetime, payload: dict) -> None:
        self._events.append(
            {"contact_id": contact_id, "kind": kind, "at": at, "payload": payload}
        )

    def events(self, contact_id: str | None = None) -> list[dict[str, Any]]:
        if contact_id is None:
            return list(self._events)
        return [e for e in self._events if e["contact_id"] == contact_id]


_SCHEMA = """
CREATE TABLE IF NOT EXISTS drafts (
    id TEXT PRIMARY KEY,
    contact_id TEXT NOT NULL,
    milestone_key TEXT NOT NULL,
    kind TEXT NOT NULL,
    bubbles TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT,
    notes TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS sends (
    milestone_key TEXT PRIMARY KEY,
    contact_id TEXT NOT NULL,
    draft_id TEXT NOT NULL,
    sent_at TEXT NOT NULL,
    provider_id TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    at TEXT NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_sends_contact ON sends(contact_id, sent_at);
CREATE INDEX IF NOT EXISTS idx_events_contact ON events(contact_id, kind, at);
"""


def _iso(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def _locked(method):
    """Serializa o acesso à ligação SQLite.

    O FastAPI corre os endpoints sincronos num threadpool, e a ligação sqlite3
    nasce no thread principal. Sem isto, o primeiro GET rebenta com
    'SQLite objects created in a thread can only be used in that same thread'.
    """

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)

    return wrapper


class SqliteStore:
    """Store duravel. Um ficheiro por instalacao (ou por tenant)."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if self.path.parent and str(self.path.parent) not in ("", "."):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    @_locked
    def close(self) -> None:
        self._conn.close()

    # -- rascunhos ---------------------------------------------------------
    @_locked
    def save_draft(self, draft: Draft) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO drafts "
            "(id, contact_id, milestone_key, kind, bubbles, status, created_at, notes) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                draft.id,
                draft.contact_id,
                draft.milestone_key,
                draft.kind,
                json.dumps(draft.bubbles, ensure_ascii=False),
                draft.status.value,
                _iso(draft.created_at) if draft.created_at else None,
                json.dumps(draft.notes, ensure_ascii=False),
            ),
        )
        self._conn.commit()

    @_locked
    def get_draft(self, draft_id: str) -> Draft:
        row = self._conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        if row is None:
            raise KeyError(f"rascunho inexistente: {draft_id}")
        return self._row_to_draft(row)

    @_locked
    def update_draft(self, draft: Draft) -> None:
        self.save_draft(draft)

    @_locked
    def list_drafts(self, status: DraftStatus | None = None) -> list[Draft]:
        if status is None:
            rows = self._conn.execute(
                "SELECT * FROM drafts ORDER BY created_at IS NULL, created_at"
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM drafts WHERE status = ? ORDER BY created_at IS NULL, created_at",
                (status.value,),
            ).fetchall()
        return [self._row_to_draft(r) for r in rows]

    @staticmethod
    def _row_to_draft(row: sqlite3.Row) -> Draft:
        created = row["created_at"]
        return Draft(
            id=row["id"],
            contact_id=row["contact_id"],
            milestone_key=row["milestone_key"],
            kind=row["kind"],
            bubbles=json.loads(row["bubbles"]),
            status=DraftStatus(row["status"]),
            created_at=datetime.fromisoformat(created) if created else None,
            notes=json.loads(row["notes"]),
        )

    # -- envios ------------------------------------------------------------
    @_locked
    def already_sent(self, milestone_key: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM sends WHERE milestone_key = ?", (milestone_key,)
        ).fetchone()
        return row is not None

    @_locked
    def mark_sent(self, draft: Draft, *, at: datetime, provider_id: str | None) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO sends "
            "(milestone_key, contact_id, draft_id, sent_at, provider_id)"
            " VALUES (?, ?, ?, ?, ?)",
            (draft.milestone_key, draft.contact_id, draft.id, _iso(at), provider_id),
        )
        self._conn.commit()

    @_locked
    def last_contact_at(self, contact_id: str) -> datetime | None:
        row = self._conn.execute(
            "SELECT MAX(sent_at) AS sent FROM sends WHERE contact_id = ?", (contact_id,)
        ).fetchone()
        sent = row["sent"] if row else None
        inbound = self.last_inbound_at(contact_id)
        candidates = [datetime.fromisoformat(sent)] if sent else []
        if inbound:
            candidates.append(inbound)
        return max(candidates) if candidates else None

    @_locked
    def last_inbound_at(self, contact_id: str) -> datetime | None:
        row = self._conn.execute(
            "SELECT MAX(at) AS at FROM events WHERE contact_id = ? AND kind = 'inbound'",
            (contact_id,),
        ).fetchone()
        at = row["at"] if row else None
        return datetime.fromisoformat(at) if at else None

    @_locked
    def sent_this_month(self, contact_id: str, year: int, month: int) -> int:
        prefix = f"{year:04d}-{month:02d}"
        row = self._conn.execute(
            "SELECT COUNT(*) AS n FROM sends WHERE contact_id = ? AND sent_at LIKE ?",
            (contact_id, f"{prefix}%"),
        ).fetchone()
        return int(row["n"]) if row else 0

    @_locked
    def sent_count_on(self, day: date) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) AS n FROM sends WHERE sent_at LIKE ?", (f"{day.isoformat()}%",)
        ).fetchone()
        return int(row["n"]) if row else 0

    @_locked
    def has_event(self, contact_id: str, kind: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM events WHERE contact_id = ? AND kind = ? LIMIT 1",
            (contact_id, kind),
        ).fetchone()
        return row is not None

    # -- eventos -----------------------------------------------------------
    @_locked
    def record_event(self, contact_id: str, kind: str, at: datetime, payload: dict) -> None:
        self._conn.execute(
            "INSERT INTO events (contact_id, kind, at, payload) VALUES (?, ?, ?, ?)",
            (contact_id, kind, _iso(at), json.dumps(payload, ensure_ascii=False)),
        )
        self._conn.commit()

    @_locked
    def events(self, contact_id: str | None = None) -> list[dict[str, Any]]:
        if contact_id is None:
            rows = self._conn.execute("SELECT * FROM events ORDER BY id").fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM events WHERE contact_id = ? ORDER BY id", (contact_id,)
            ).fetchall()
        return [
            {
                "contact_id": r["contact_id"],
                "kind": r["kind"],
                "at": datetime.fromisoformat(r["at"]),
                "payload": json.loads(r["payload"]),
            }
            for r in rows
        ]
