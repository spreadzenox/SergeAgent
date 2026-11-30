#!/usr/bin/env python3
"""Les pipelines, leurs étapes et leurs interrupteurs.

Serge a plusieurs pipelines (le B2B, le B2C), chacun avec ses étapes dans
l'ordre de sa chaîne. Tout est en base : ``pipelines`` et
``pipeline_steps``, remplies par ``config/pipeline.yaml`` (sections
``pipelines`` et ``steps``). Ce fichier ne connaît le nom d'aucune étape.

Une étape coupée ne lance plus aucune de ses invocations : la file saute
les tâches dont l'invocation appartient à cette étape. Un pipeline coupé
coupe toutes ses étapes.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from typing import Any

# Les textes d'une étape, montrés dans Mission Control, et son icône.
TEXTES = ('titre', 'pourquoi', 'argent', 'dependance', 'comment', 'icon')
# Les étapes dans l'ordre : pipeline par pipeline, puis par rang.
ORDRE = (
    ' FROM pipeline_steps s LEFT JOIN pipelines p ON p.id=s.pipeline_id'
    ' ORDER BY COALESCE(p.rang, 0), s.pipeline_id, s.rang, s.id'
)


class EtapeError(ValueError):
    """Étape ou pipeline inconnu."""


def seed_steps(conn: sqlite3.Connection, data: Mapping[str, Any]) -> None:
    """Ajoute les pipelines et les étapes de ``pipeline.yaml`` qui ne sont
    pas encore en base, et les textes qui manquent à une étape déjà là
    (une migration ancienne pose les étapes du B2B sans leurs textes).
    Rien n'est écrasé : ni un texte déjà écrit, ni un interrupteur.

    Raises:
        EtapeError: Une étape sans pipeline, ou d'un pipeline inconnu.
    """
    from serge.horloge import iso_utc

    now = iso_utc()
    for rang, pipeline in enumerate(data.get('pipelines') or []):
        conn.execute(
            'INSERT OR IGNORE INTO pipelines(id, title, rang, enabled,'
            ' updated_at) VALUES(?,?,?,1,?)',
            (str(pipeline['id']), str(pipeline.get('title', '')), rang, now),
        )
    connus = {str(r[0]) for r in conn.execute('SELECT id FROM pipelines')}
    rangs: dict[str, int] = {}
    for step in data.get('steps') or []:
        ident, pipeline = str(step['id']), str(step.get('pipeline') or '')
        if pipeline not in connus:
            raise EtapeError(
                f'étape {ident} : pipeline inconnu « {pipeline} »'
            )
        rang = rangs.get(pipeline, 0)
        rangs[pipeline] = rang + 1
        conn.execute(
            'INSERT OR IGNORE INTO pipeline_steps(id, pipeline_id, enabled,'
            ' rang, updated_at) VALUES(?,?,1,?,?)',
            (ident, pipeline, rang, now),
        )
        for texte in TEXTES:
            conn.execute(
                f"UPDATE pipeline_steps SET {texte}=? WHERE id=? AND {texte}=''",
                (str(step.get(texte, '')).strip(), ident),
            )


def etats_etapes(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    """L'état de chaque étape, pipeline par pipeline, dans l'ordre.

    Returns:
        ``{id: {marche, rang, pipeline}}`` ; ``marche`` est faux si
        l'étape ou son pipeline est coupé.
    """
    return {
        str(row[0]): {
            'marche': bool(row[1]) and bool(row[2]),
            'rang': int(row[3]),
            'pipeline': str(row[4]),
        }
        for row in conn.execute(
            'SELECT s.id, s.enabled, COALESCE(p.enabled, 1), s.rang,'
            ' s.pipeline_id' + ORDRE
        ).fetchall()
    }


def etapes_coupees(conn: sqlite3.Connection) -> frozenset[str]:
    """Les étapes coupées (vide si tout est en marche)."""
    return frozenset(
        ident
        for ident, spec in etats_etapes(conn).items()
        if not spec['marche']
    )


def pipelines(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Les pipelines dans l'ordre : ``[{id, titre, marche}]``."""
    return [
        {
            'id': str(row[0]),
            'titre': str(row[1] or row[0]),
            'marche': bool(row[2]),
        }
        for row in conn.execute(
            'SELECT id, title, enabled FROM pipelines ORDER BY rang, id'
        ).fetchall()
    ]


def marque_de_ticket(conn: sqlite3.Connection, pipeline: str) -> str:
    """Ce qui précède le titre d'un ticket ouvert par une tâche de ce
    pipeline : « B2C — ». Rien pour le premier pipeline (le B2B), dont les
    titres restent ceux d'avant, ni hors étape."""
    if not pipeline:
        return ''
    rows = conn.execute(
        'SELECT id, title FROM pipelines ORDER BY rang, id'
    ).fetchall()
    if not rows or str(rows[0][0]) == pipeline:
        return ''
    titre = next((str(t or i) for i, t in rows if str(i) == pipeline), '')
    return f'{titre} — ' if titre else ''


def pipeline_of_step(conn: sqlite3.Connection, step_id: str) -> str:
    """Le pipeline d'une étape, ou ``''`` (pas d'étape, étape inconnue)."""
    row = conn.execute(
        'SELECT pipeline_id FROM pipeline_steps WHERE id=?', (step_id,)
    ).fetchone()
    return str(row[0]) if row else ''


def precedente(conn: sqlite3.Connection, ident: str) -> str:
    """L'étape d'avant dans la chaîne de son pipeline, ou ``''`` pour la
    première."""
    row = conn.execute(
        'SELECT a.id FROM pipeline_steps a JOIN pipeline_steps b'
        ' ON b.id=? AND a.pipeline_id=b.pipeline_id AND a.rang<b.rang'
        ' ORDER BY a.rang DESC LIMIT 1',
        (ident,),
    ).fetchone()
    return str(row[0]) if row else ''


def fiche_etape(conn: sqlite3.Connection, ident: str) -> dict[str, Any] | None:
    """Les textes d'une étape, ou ``None`` si elle est inconnue.

    Returns:
        ``{titre, pourquoi, argent, dependance, comment, doc_md,
        files_sha, updated_at, pipeline}``.
    """
    colonnes = (*TEXTES, 'doc_md', 'files_sha', 'updated_at')
    row = conn.execute(
        f'SELECT {", ".join(colonnes)}, pipeline_id FROM pipeline_steps'
        ' WHERE id=?',
        (ident,),
    ).fetchone()
    if row is None:
        return None
    fiche = {nom: str(row[i] or '') for i, nom in enumerate(colonnes)}
    return {**fiche, 'pipeline': str(row[len(colonnes)])}


def set_etape_marche(
    conn: sqlite3.Connection, ident: str, marche: bool
) -> dict[str, Any]:
    """Coupe ou remet en marche une étape.

    Args:
        conn: Connexion à la base (commit par l'appelant).
        ident: Id d'étape.
        marche: True = ses invocations peuvent tourner.

    Returns:
        ``{id, marche}`` : l'interrupteur de l'étape elle-même.

    Raises:
        EtapeError: Id inconnu.
    """
    cursor = conn.execute(
        'UPDATE pipeline_steps SET enabled=? WHERE id=?',
        (1 if marche else 0, ident),
    )
    if cursor.rowcount != 1:
        raise EtapeError(f'étape inconnue : {ident}')
    return {'id': ident, 'marche': marche}


def set_pipeline_marche(
    conn: sqlite3.Connection, ident: str, marche: bool
) -> dict[str, Any]:
    """Coupe ou remet en marche un pipeline entier.

    Raises:
        EtapeError: Id inconnu.
    """
    from serge.horloge import iso_utc

    cursor = conn.execute(
        'UPDATE pipelines SET enabled=?, updated_at=? WHERE id=?',
        (1 if marche else 0, iso_utc(), ident),
    )
    if cursor.rowcount != 1:
        raise EtapeError(f'pipeline inconnu : {ident}')
    return {'id': ident, 'marche': marche}
