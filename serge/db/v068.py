#!/usr/bin/env python3
"""Migration v68 : les consignes des humains, à tout instant (décision Q138).

- ``consignes`` : ce qu'un humain dit à Serge sur un business, depuis la
  fiche du business dans Mission Control, avec les noms des fichiers
  joints (``fichiers``, un par ligne ; les fichiers sont rangés dans
  ``files/<business>/fichiers-des-humains/``). La tâche qui travaille sur
  ce business la reçoit avant son prochain appel au modèle
  (``serge/consignes.py``).
- La vue ``demandes_des_humains`` : les réponses écrites aux tickets d'un
  business, et ses consignes. C'est ce que lit « Ce que les humains ont
  demandé ». Une consigne y a pour ticket ``consigne`` ; ses fichiers sont
  nommés à la fin de son texte.

Exemple : « sois plus laxiste sur les fausses notes », avec
``sol4-de-mon-piano.wav``.
"""

from __future__ import annotations

import sqlite3

SCRIPT = """
CREATE TABLE IF NOT EXISTS consignes (
    id TEXT PRIMARY KEY,
    venture_id TEXT NOT NULL,
    text TEXT NOT NULL DEFAULT '',
    fichiers TEXT NOT NULL DEFAULT '',
    answered_by TEXT NOT NULL DEFAULT '',
    trial INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_consignes_venture
    ON consignes(venture_id, created_at);
DROP VIEW IF EXISTS demandes_des_humains;
CREATE VIEW demandes_des_humains AS
    SELECT id, venture_id, ticket_type, acte, text, created_at, trial
    FROM ticket_answers
    UNION ALL
    SELECT id, venture_id, 'consigne', 'mission_control',
        text || CASE WHEN fichiers = '' THEN ''
            ELSE char(10) || 'Fichiers joints : '
                || replace(fichiers, char(10), ', ')
                || ' (dans un chantier : /work/fichiers-des-humains/).'
        END,
        created_at, trial
    FROM consignes;
"""


def apply_v068(connection: sqlite3.Connection) -> None:
    """Crée la table des consignes et la vue des demandes des humains."""
    connection.executescript(SCRIPT)
