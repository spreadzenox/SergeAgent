#!/usr/bin/env python3
"""Migration v65 : un appel à une heure convenue (décision Q127).

Deux ajouts :

- ``touches.scheduled_at`` : l'heure où l'envoi doit partir, par exemple
  un rendez-vous téléphonique (``2026-12-02T10:00``, heure de Paris si elle
  n'a pas de fuseau). Vide : il part dès que possible, comme avant.
  « Envoyer un message » attend cette heure (``serge/conversations/send.py``) ;
- le type ``datetime`` d'un champ de réponse d'une invocation : une date et
  une heure, vérifiées par le code avant usage, comme les autres types.
  SQLite ne sait pas modifier une contrainte : la table des champs est
  recréée, avec ses lignes.
"""

from __future__ import annotations

import sqlite3

SCRIPT = """
CREATE TABLE IF NOT EXISTS invocation_output_fields_v65 (
    invocation_id TEXT NOT NULL,
    path TEXT NOT NULL,
    type TEXT NOT NULL
        CHECK (type IN ('text', 'number', 'bool', 'list', 'choice',
                        'datetime')),
    choices TEXT NOT NULL DEFAULT '',
    required INTEGER NOT NULL DEFAULT 1 CHECK (required IN (0, 1)),
    description TEXT NOT NULL DEFAULT '',
    position INTEGER NOT NULL DEFAULT 0,
    min_items TEXT NOT NULL DEFAULT '',
    max_items TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (invocation_id, path)
);
INSERT INTO invocation_output_fields_v65(invocation_id, path, type, choices,
    required, description, position, min_items, max_items)
    SELECT invocation_id, path, type, choices, required, description,
        position, min_items, max_items FROM invocation_output_fields;
DROP TABLE invocation_output_fields;
ALTER TABLE invocation_output_fields_v65 RENAME TO invocation_output_fields;
"""


def apply_v065(connection: sqlite3.Connection) -> None:
    """Ajoute l'heure d'un envoi et le type ``datetime`` d'un champ."""
    have = {
        str(r[1]) for r in connection.execute('PRAGMA table_info(touches)')
    }
    if 'scheduled_at' not in have:
        connection.execute(
            "ALTER TABLE touches ADD COLUMN scheduled_at TEXT NOT NULL DEFAULT ''"
        )
    connection.executescript(SCRIPT)
