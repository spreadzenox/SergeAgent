#!/usr/bin/env python3
"""Mission Control : la fiche d'un business du B2C (décision Q131).

Une idée pour des particuliers n'a ni contacts, ni campagnes, ni points :
sa fiche montre ce que le B2C sait d'elle. Aujourd'hui, sa fiche d'idée
(pour qui, le prix habituel du service et celui de Serge, ce qu'une
vidéo de trente secondes montrerait, l'action qui compte comme
« utiliser le produit ») et les pages qui prouvent le besoin.

Exemple : « Mon bail en clair », pour des locataires qui signent un bail,
150 € chez un avocat contre 9 €, choisie pour un test parce qu'elle se
filme bien.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from serge.mc.libelles import LIFECYCLE
from serge.mc.proj_objet_base import _champs


def titre_pipeline(conn: sqlite3.Connection, pipeline_id: str) -> str:
    """Le nom d'un pipeline pour un humain : « B2B », « B2C »."""
    row = conn.execute(
        'SELECT title FROM pipelines WHERE id=?', (pipeline_id,)
    ).fetchone()
    return str(row[0] or pipeline_id) if row else pipeline_id


def fiche_b2c(
    conn: sqlite3.Connection,
    row: sqlite3.Row,
    actions: list[dict[str, Any]],
) -> dict[str, Any]:
    """La fiche d'un business du B2C, dans la forme de toutes les fiches."""
    ident = str(row['id'])
    idee = conn.execute(
        'SELECT audience, usual_price, serge_price, video_pitch,'
        ' usage_action FROM b2c_ideas WHERE venture_id=?',
        (ident,),
    ).fetchone()
    audience, habituel, prix, video, usage = (
        (str(x or '') for x in idee) if idee else ('',) * 5
    )
    preuves = conn.execute(
        'SELECT p.title, p.url FROM b2c_idea_sources s'
        ' JOIN b2c_pages p ON p.id=s.page_id WHERE s.venture_id=?'
        ' ORDER BY p.fetched_at, p.id',
        (ident,),
    ).fetchall()
    cadres = []
    if preuves:
        cadres.append(
            {
                'titre': 'Les pages qui prouvent le besoin',
                'champs': [
                    {'k': str(t or u), 'v': str(u)} for t, u in preuves
                ],
            }
        )
    return {
        'type': 'venture',
        'id': ident,
        'titre': row['name'] or ident,
        'pourquoi': 'Une idée pour des particuliers (B2C), de sa recherche'
        ' à ses clients.',
        'actions': actions,
        'cadres': cadres,
        'champs': _champs(
            [
                ('Pipeline', titre_pipeline(conn, str(row['pipeline_id']))),
                (
                    'Où on en est',
                    LIFECYCLE.get(row['lifecycle'], row['lifecycle']),
                ),
                (
                    'Business d’essai',
                    'oui : il suit le pipeline dans le couloir d’essai, à'
                    ' part des vrais business, et ne prend aucune place'
                    if row['trial']
                    else 'non',
                ),
                ('Ce que fait le produit', row['description'] or '—'),
                ('Pour qui', audience or '—'),
                ('Prix habituel du service', habituel or '—'),
                ('Prix de Serge', prix or '—'),
                ('Ce que montrerait une vidéo', video or '—'),
                ('Ce qui compte comme « utiliser »', usage or '—'),
                ('Ce qui a été observé', row['observations'] or '—'),
                ('Pourquoi elle a été choisie', row['choice_reason'] or '—'),
            ]
        ),
        'enfants': [],
        'preuve': '',
    }
