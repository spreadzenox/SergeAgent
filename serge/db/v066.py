#!/usr/bin/env python3
"""Migration v66 : deux pipelines, B2B et B2C (décision Q131).

Serge a un second pipeline, pour des particuliers : mêmes outils et même
façon de décrire les invocations, mais ses propres étapes et ses propres
tables. Cette migration pose ce qui les distingue, et les tables de la
première étape du B2C (chercher des idées).

Ce qui est commun aux deux pipelines :

- ``pipelines`` : un pipeline, son titre, son rang d'affichage et son
  interrupteur (``enabled``). Exemple : ``b2b``, ``b2c``. Les lignes
  viennent de ``config/pipeline.yaml`` ;
- ``pipeline_steps.pipeline_id`` : le pipeline d'une étape. Les huit
  étapes d'avant sont du B2B ;
- ``pipeline_steps.icon`` : le nom de son icône dans Mission Control
  (``radar``, ``video``…) ;
- ``ventures.pipeline_id`` : le pipeline d'un business. Le registre des
  business reste commun (le chantier, les tickets, les mises en ligne
  portent le numéro d'un business) ; une tâche d'une étape du B2C n'y voit
  et n'y écrit que des business du B2C (``serge/trial.py``).

Ce qui est propre au B2C, sur le modèle des tables du cycle d'écoute :

- ``b2c_cycles`` : un cycle de recherche d'idées, avec son texte de
  guidage (l'idée qu'un humain suggère) ;
- ``b2c_pages`` : les pages gardées, avec leur aperçu et leur étiquette
  de tri ;
- ``b2c_ideas`` : la fiche d'une idée, une par business : pour qui, le
  prix habituel du service et celui de Serge, ce qu'une vidéo de trente
  secondes montrerait, et l'action qui compte comme « utiliser le
  produit ». Exemple : « des locataires », « 150 € chez un avocat »,
  « 9 € », « on colle son bail, les clauses illégales s'allument en
  rouge », « une analyse de bail lancée ». Le nom, la description et ce
  qui a été observé restent sur le business (``ventures``) ;
- ``b2c_idea_sources`` : les pages qui prouvent le besoin d'une idée.
"""

from __future__ import annotations

import sqlite3

SCRIPT = """
CREATE TABLE IF NOT EXISTS pipelines (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    rang INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS b2c_cycles (
    id TEXT PRIMARY KEY,
    guide TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'OPEN',
    created_at TEXT NOT NULL,
    started_at TEXT NOT NULL DEFAULT '',
    finished_at TEXT NOT NULL DEFAULT '',
    choice_note TEXT NOT NULL DEFAULT '',
    trial INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS b2c_pages (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL DEFAULT 'web',
    url TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    excerpt TEXT NOT NULL DEFAULT '',
    fetched_at TEXT NOT NULL DEFAULT '',
    cycle_id TEXT NOT NULL DEFAULT '',
    label TEXT NOT NULL DEFAULT ''
        CHECK (label IN ('', 'besoin_nouveau', 'bruit', 'enrichit',
                         'preuve')),
    labelled_at TEXT NOT NULL DEFAULT '',
    trial INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS b2c_pages_cycle ON b2c_pages(cycle_id, label);
CREATE TABLE IF NOT EXISTS b2c_ideas (
    id TEXT PRIMARY KEY,
    venture_id TEXT NOT NULL UNIQUE,
    cycle_id TEXT NOT NULL DEFAULT '',
    audience TEXT NOT NULL DEFAULT '',
    usual_price TEXT NOT NULL DEFAULT '',
    serge_price TEXT NOT NULL DEFAULT '',
    video_pitch TEXT NOT NULL DEFAULT '',
    usage_action TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS b2c_idea_sources (
    venture_id TEXT NOT NULL,
    page_id TEXT NOT NULL,
    cycle_id TEXT NOT NULL,
    PRIMARY KEY (venture_id, page_id, cycle_id)
);
"""


def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {
        str(row[1])
        for row in connection.execute(f'PRAGMA table_info("{table}")')
    }


def apply_v066(connection: sqlite3.Connection) -> None:
    """Pose les pipelines, le pipeline d'une étape et d'un business, et
    les tables de la recherche d'idées du B2C."""
    connection.executescript(SCRIPT)
    for table in ('pipeline_steps', 'ventures'):
        if 'pipeline_id' not in _columns(connection, table):
            connection.execute(
                f'ALTER TABLE "{table}" ADD COLUMN pipeline_id'
                " TEXT NOT NULL DEFAULT 'b2b'"
            )
    if 'icon' not in _columns(connection, 'pipeline_steps'):
        connection.execute(
            "ALTER TABLE pipeline_steps ADD COLUMN icon TEXT NOT NULL DEFAULT ''"
        )
