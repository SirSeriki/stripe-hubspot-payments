"""Charges waiting to be checked. Ten events about one charge become one row."""

import sqlite3


class Queue:
    def __init__(self, path: str):
        self.db = sqlite3.connect(path)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS waiting (charge TEXT PRIMARY KEY, version INTEGER)"
        )

    def add(self, charge: str) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO waiting VALUES (?, 1) "
                "ON CONFLICT (charge) DO UPDATE SET version = version + 1",
                (charge,),
            )

    def waiting(self) -> list[tuple[str, int]]:
        return self.db.execute("SELECT charge, version FROM waiting ORDER BY rowid").fetchall()

    def done(self, charge: str, version: int) -> None:
        """Remove the row, unless a new event arrived while it was being worked on."""
        with self.db:
            self.db.execute(
                "DELETE FROM waiting WHERE charge = ? AND version = ?", (charge, version)
            )
