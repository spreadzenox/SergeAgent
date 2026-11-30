#!/usr/bin/env python3
"""Mission Control : la fiche d'un business du B2C (décision Q131).

Une idée pour des particuliers n'a ni contacts, ni campagnes, ni points :
sa fiche montre ce que le B2C sait d'elle : sa fiche d'idée (pour qui, le
prix habituel du service et celui de Serge, ce qu'une vidéo de trente
secondes montrerait, l'action qui compte comme « utiliser le produit »),
les pages qui prouvent le besoin, puis, au fil du pipeline, son plan, ses
passages de construction, ses vidéos et leurs vues, les compteurs de son
produit, le bilan de son test et ce qui est en ligne (décision Q132).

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


def _lignes(
    conn: sqlite3.Connection, titre: str, sql: str, ident: str
) -> list[dict[str, Any]]:
    """Un cadre « clé : valeur » par ligne de la requête, s'il y en a."""
    rows = conn.execute(sql, (ident,)).fetchall()
    if not rows:
        return []
    return [
        {
            'titre': titre,
            'champs': [{'k': str(k), 'v': str(v)} for k, v in rows],
        }
    ]


def _cadres_du_produit(
    conn: sqlite3.Connection, ident: str
) -> list[dict[str, Any]]:
    """Le plan, les passages, les vidéos, les compteurs, le bilan, et ce qui
    est en ligne : ceux qui ont quelque chose."""
    plan = conn.execute(
        'SELECT kind, status, price, deliverable, plan FROM b2c_plans'
        ' WHERE venture_id=? ORDER BY created_at DESC, rowid DESC LIMIT 1',
        (ident,),
    ).fetchone()
    cadres: list[dict[str, Any]] = []
    if plan:
        quoi = (
            'Petit produit gratuit' if plan[0] == 'poc' else 'Produit payant'
        )
        cadres.append(
            {
                'titre': f'Le plan ({quoi}, {plan[1]})',
                'champs': [
                    {'k': 'Prix', 'v': str(plan[2] or '—')},
                    {
                        'k': 'Ce que le client obtient',
                        'v': str(plan[3] or '—'),
                    },
                ],
                'pre': str(plan[4] or ''),
            }
        )
    cadres += _lignes(
        conn,
        'Les passages de construction',
        "SELECT 'Passage ' || pass || ' (' || status || ')',"
        " COALESCE(NULLIF(verdict, ''), 'pas encore relu') || ' — '"
        ' || substr(report, 1, 300) FROM b2c_builds WHERE venture_id=?'
        ' ORDER BY created_at DESC LIMIT 6',
        ident,
    )
    cadres += _lignes(
        conn,
        'Les vidéos et leurs vues',
        "SELECT CASE WHEN number > 0 THEN 'Vidéo ' || number || ' du test'"
        " ELSE 'Vidéo' END || ' (' || status || ')',"
        " 'TikTok ' || tiktok_views || ' vues, Instagram ' ||"
        " instagram_views || ' vues' || CASE WHEN views_read_at <> ''"
        " THEN ' (relevé du ' || substr(views_read_at, 1, 10) || ')'"
        " ELSE '' END || ' — ' || substr(angle, 1, 160)"
        ' FROM videos WHERE venture_id=? ORDER BY created_at LIMIT 20',
        ident,
    )
    cadres += _lignes(
        conn,
        'Les compteurs du produit',
        "SELECT 'Relevé du ' || substr(created_at, 1, 16),"
        " visitors || ' visiteurs, ' || usages || ' usages, ' || signups"
        " || ' inscrits' FROM b2c_metrics WHERE venture_id=?"
        ' ORDER BY created_at DESC LIMIT 5',
        ident,
    )
    bilan = conn.execute(
        'SELECT figures, recommendation, summary, decision FROM'
        ' b2c_test_reports WHERE venture_id=?'
        ' ORDER BY created_at DESC, rowid DESC LIMIT 1',
        (ident,),
    ).fetchone()
    if bilan:
        decision = f' ; décision : {bilan[3]}' if bilan[3] else ''
        cadres.append(
            {
                'titre': f'Le bilan du test (Serge recommande : {bilan[1] or "—"}{decision})',
                'pre': f'{bilan[0]}\n\n{bilan[2]}'.strip(),
            }
        )
    cadres += _lignes(
        conn,
        'En ligne',
        "SELECT target || ' (v' || version || ')',"
        " 'https://' || hostname || ' — ' || status FROM deployments"
        ' WHERE venture_id=? ORDER BY target DESC',
        ident,
    )
    return cadres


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
    cadres = _cadres_du_produit(conn, ident)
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
