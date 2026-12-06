#!/usr/bin/env python3
"""Migration v69 : les notes, les épisodes et à qui va une leçon (décision
Q140).

- ``notes`` : ce qu'une invocation note à chaud pendant son travail, sans
  validation : une astuce, un piège, ce qui l'a fait galérer. Chaque note
  appartient à un épisode (``episode_id``) et à un business
  (``venture_id``, vide hors business). ``concluded_by`` : la tâche qui en
  a tiré les leçons, à la fin de l'épisode (vide d'ici là).
- ``episodes`` : les grandes étapes du travail (le POC, une vidéo…), dont
  la fin fait relire les notes. ``is_default`` : l'épisode des
  invocations qui ne sont dans aucun autre (le travail de tous les jours).
- ``episode_members`` : qui est dans un épisode, une étape entière
  (``step_id``) ou une invocation (``invocation_id``).
- ``lesson_recipients`` : les invocations à qui va une leçon ;
  ``kept_at`` : quand un humain l'a gardée (vide tant qu'elle est
  proposée). Une invocation reçoit au plus 5 leçons gardées (réglage) ;
  au-delà, la plus ancienne s'en va.
- ``lessons.replaces`` : les leçons qu'une leçon proposée remplace (des
  numéros, un par ligne) ; ``lessons.task_id`` : la tâche qui l'a
  proposée.

Exemple : le monteur note « les débuts de scène écrits à la main se
décalent quand la voix change » ; quand la vidéo est validée, « Tirer les
leçons d'un épisode » en fait une leçon pour le monteur seul.
"""

from __future__ import annotations

import sqlite3

SCRIPT = """
CREATE TABLE IF NOT EXISTS notes (
    id TEXT PRIMARY KEY,
    invocation_id TEXT NOT NULL,
    task_id TEXT NOT NULL DEFAULT '',
    venture_id TEXT NOT NULL DEFAULT '',
    episode_id TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL,
    concluded_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notes_episode
    ON notes(episode_id, venture_id, concluded_by);
CREATE TABLE IF NOT EXISTS episodes (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
    deleted_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS episode_members (
    episode_id TEXT NOT NULL,
    step_id TEXT NOT NULL DEFAULT '',
    invocation_id TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (episode_id, step_id, invocation_id),
    CHECK ((step_id = '') <> (invocation_id = ''))
);
CREATE TABLE IF NOT EXISTS lesson_recipients (
    lesson_id TEXT NOT NULL,
    invocation_id TEXT NOT NULL,
    kept_at TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (lesson_id, invocation_id)
);
CREATE INDEX IF NOT EXISTS idx_lesson_recipients_invocation
    ON lesson_recipients(invocation_id, kept_at);
"""


def apply_v069(connection: sqlite3.Connection) -> None:
    """Crée les notes, les épisodes et les destinataires des leçons."""
    connection.executescript(SCRIPT)
    have = {
        str(r[1]) for r in connection.execute('PRAGMA table_info(lessons)')
    }
    for column in ('replaces', 'task_id'):
        if column not in have:
            connection.execute(
                f'ALTER TABLE lessons ADD COLUMN {column} TEXT NOT NULL'
                " DEFAULT ''"
            )
