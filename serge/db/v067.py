#!/usr/bin/env python3
"""Migration v67 : le reste du pipeline B2C (décision Q132).

Les tables du produit B2C, sur le modèle de celles du B2B, sans ce qui sert
à la prospection (canal, prospects, relances) :

- ``b2c_plans`` : le plan du petit produit gratuit (``kind`` ``poc``) puis
  du produit payant (``product``) ; ``b2c_critiques`` : les remarques du
  critique ; ``b2c_builds`` : les passages de construction ;
  ``b2c_sheets`` et ``b2c_faq`` : la fiche produit et ses questions
  fréquentes ; ``b2c_offers`` : les offres du produit payant, par mois, par
  an ou à l'unité (``once``) ; ``b2c_reviews`` : le point du lundi sur un
  produit en vente.

Ce qui n'existe qu'en B2C :

- ``b2c_video_angles`` : ce qu'une vidéo à faire doit montrer. Les trois
  du test (``purpose`` ``test``, ``number`` 1 à 3) viennent du plan du
  petit produit ; celles d'un produit en vente (``vie``), du point du
  lundi ;
- ``b2c_metrics`` : chaque relevé des compteurs que le produit tient
  (visiteurs, usages, inscrits à la liste d'attente) ;
- ``b2c_test_reports`` : le bilan d'un test par les vidéos, avec la
  recommandation de Serge (``garder``, ``prolonger``, ``arreter``) et la
  décision d'un humain ;
- ``b2c_choices`` : l'idée que Serge propose comme produit principal du
  B2C, et ce qu'un humain en a décidé ;
- sur ``videos`` (commune aux deux pipelines) : le rang d'une vidéo dans
  son test (``number``) et ses vues relevées sur chaque appli.

Exemple : « Mon bail en clair » a trois angles de test ; sa vidéo 1 a
1 200 vues sur TikTok ; le relevé du jour compte 31 visiteurs, 12 usages
et 4 inscrits ; le bilan recommande de la garder.
"""

from __future__ import annotations

import sqlite3

SCRIPT = """
CREATE TABLE IF NOT EXISTS b2c_plans (
    id TEXT PRIMARY KEY,
    venture_id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('poc', 'product')),
    round INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'draft',
    hypothesis TEXT NOT NULL DEFAULT '',
    target TEXT NOT NULL DEFAULT '',
    price TEXT NOT NULL DEFAULT '',
    deliverable TEXT NOT NULL DEFAULT '',
    plan TEXT NOT NULL DEFAULT '',
    scenarios TEXT NOT NULL DEFAULT '',
    challenge TEXT NOT NULL DEFAULT '',
    owner_notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS b2c_plans_venture
    ON b2c_plans(venture_id, created_at);
CREATE TABLE IF NOT EXISTS b2c_critiques (
    id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL,
    venture_id TEXT NOT NULL DEFAULT '',
    round INTEGER NOT NULL DEFAULT 1,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS b2c_critiques_plan ON b2c_critiques(plan_id);
CREATE TABLE IF NOT EXISTS b2c_builds (
    id TEXT PRIMARY KEY,
    venture_id TEXT NOT NULL,
    deliverable TEXT NOT NULL DEFAULT '',
    pass INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'built',
    report TEXT NOT NULL DEFAULT '',
    verdict TEXT NOT NULL DEFAULT '',
    remarks TEXT NOT NULL DEFAULT '',
    review TEXT NOT NULL DEFAULT '',
    owner_notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS b2c_builds_venture
    ON b2c_builds(venture_id, created_at);
CREATE TABLE IF NOT EXISTS b2c_sheets (
    id TEXT PRIMARY KEY,
    venture_id TEXT NOT NULL UNIQUE,
    summary TEXT NOT NULL DEFAULT '',
    limits TEXT NOT NULL DEFAULT '',
    price TEXT NOT NULL DEFAULT '',
    delays TEXT NOT NULL DEFAULT '',
    usage TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS b2c_faq (
    id TEXT PRIMARY KEY,
    venture_id TEXT NOT NULL,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS b2c_offers (
    id TEXT PRIMARY KEY,
    venture_id TEXT NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    main TEXT NOT NULL DEFAULT 'non',
    amount_cents INTEGER NOT NULL DEFAULT 0,
    interval TEXT NOT NULL DEFAULT 'month'
        CHECK (interval IN ('month', 'year', 'once')),
    includes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS b2c_offers_venture ON b2c_offers(venture_id);
CREATE TABLE IF NOT EXISTS b2c_reviews (
    id TEXT PRIMARY KEY,
    venture_id TEXT NOT NULL,
    cause TEXT NOT NULL DEFAULT 'semaine',
    request_id TEXT NOT NULL DEFAULT '',
    product_action TEXT NOT NULL DEFAULT 'rien',
    product_notes TEXT NOT NULL DEFAULT '',
    videos TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    version_status TEXT NOT NULL DEFAULT 'none',
    version TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS b2c_reviews_venture
    ON b2c_reviews(venture_id, version_status);
CREATE TABLE IF NOT EXISTS b2c_video_angles (
    id TEXT PRIMARY KEY,
    venture_id TEXT NOT NULL,
    purpose TEXT NOT NULL DEFAULT 'test' CHECK (purpose IN ('test', 'vie')),
    number INTEGER NOT NULL DEFAULT 0,
    angle TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS b2c_video_angles_venture
    ON b2c_video_angles(venture_id, purpose, number);
CREATE TABLE IF NOT EXISTS b2c_metrics (
    id TEXT PRIMARY KEY,
    venture_id TEXT NOT NULL,
    visitors INTEGER NOT NULL DEFAULT 0,
    usages INTEGER NOT NULL DEFAULT 0,
    signups INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS b2c_metrics_venture
    ON b2c_metrics(venture_id, created_at);
CREATE TABLE IF NOT EXISTS b2c_test_reports (
    id TEXT PRIMARY KEY,
    venture_id TEXT NOT NULL,
    views INTEGER NOT NULL DEFAULT 0,
    visitors INTEGER NOT NULL DEFAULT 0,
    usages INTEGER NOT NULL DEFAULT 0,
    signups INTEGER NOT NULL DEFAULT 0,
    figures TEXT NOT NULL DEFAULT '',
    recommendation TEXT NOT NULL DEFAULT ''
        CHECK (recommendation IN ('', 'garder', 'prolonger', 'arreter')),
    summary TEXT NOT NULL DEFAULT '',
    decision TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS b2c_test_reports_venture
    ON b2c_test_reports(venture_id);
CREATE TABLE IF NOT EXISTS b2c_choices (
    id TEXT PRIMARY KEY,
    proposed_venture_id TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'PROPOSED'
        CHECK (status IN ('PROPOSED', 'DECIDED')),
    decision TEXT NOT NULL DEFAULT '',
    chosen_venture_id TEXT NOT NULL DEFAULT '',
    trial INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

VIDEOS = (
    ('number', 'INTEGER NOT NULL DEFAULT 0'),
    ('tiktok_views', 'INTEGER NOT NULL DEFAULT 0'),
    ('instagram_views', 'INTEGER NOT NULL DEFAULT 0'),
    ('views_read_at', "TEXT NOT NULL DEFAULT ''"),
)


def apply_v067(connection: sqlite3.Connection) -> None:
    """Crée les tables du produit et du test B2C ; les vues d'une vidéo."""
    connection.executescript(SCRIPT)
    colonnes = {
        str(r[1]) for r in connection.execute('PRAGMA table_info(videos)')
    }
    for nom, sorte in VIDEOS:
        if nom not in colonnes:
            connection.execute(f'ALTER TABLE videos ADD COLUMN {nom} {sorte}')
