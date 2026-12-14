#!/usr/bin/env python3
"""Migration v70 : l'effort de réflexion d'une invocation, et la
bibliothèque des scènes vidéo (décision Q144).

- ``invocations.effort`` : l'effort de réflexion demandé au modèle
  (``low``, ``medium``, ``high``, ``xhigh``, ``max``), réglé sur la fiche de
  l'invocation dans Mission Control ; vide : celui du modèle. Exemple : le
  monteur à ``medium`` réfléchit avant de placer ses scènes.
- ``video_scenes`` : les scènes vidéo qu'un monteur a créées sur mesure et
  que la relecture a gardées. Chaque nouvelle vidéo peut s'en resservir,
  comme des scènes de l'atelier. ``path`` : le fichier sur le serveur ;
  ``deleted_at`` : retirée depuis Mission Control (plus proposée).
"""

from __future__ import annotations

import sqlite3

SCRIPT = """
CREATE TABLE IF NOT EXISTS video_scenes (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    venture_id TEXT NOT NULL DEFAULT '',
    video_id TEXT NOT NULL DEFAULT '',
    task_id TEXT NOT NULL DEFAULT '',
    path TEXT NOT NULL,
    created_at TEXT NOT NULL,
    deleted_at TEXT NOT NULL DEFAULT ''
);
"""

EFFORT = (
    "effort TEXT NOT NULL DEFAULT '' CHECK"
    " (effort IN ('', 'low', 'medium', 'high', 'xhigh', 'max'))"
)


def apply_v070(connection: sqlite3.Connection) -> None:
    """Ajoute l'effort des invocations et la table des scènes."""
    colonnes = {
        str(r[1]) for r in connection.execute('PRAGMA table_info(invocations)')
    }
    if 'effort' not in colonnes:
        connection.execute(f'ALTER TABLE invocations ADD COLUMN {EFFORT}')
    connection.executescript(SCRIPT)
