"""Read-only evidence interface, deliberately separate from protected adapters."""
from typing import Protocol

class EvidenceReader(Protocol):
    def receipt(self, action_id: str) -> dict | None: ...

class Repository:
    def __init__(self, database):
        self._db = database

    def receipt(self, action_id):
        with self._db.connection() as c:
            row = c.execute('SELECT receipt_id,action_id,decision_id,tool_id,committed_at FROM tool_receipts WHERE action_id=?', (action_id,)).fetchone()
            return dict(row) if row else None
