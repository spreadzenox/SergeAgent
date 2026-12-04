#!/usr/bin/env python3
"""« Noter une leçon » : une invocation note elle-même ce qu'elle a appris
(décision Q139).

Toute invocation LLM peut appeler cet outil, sans attendre qu'un humain la
corrige : elle vient d'apprendre quelque chose qui servira la prochaine
fois. La leçon naît « proposée » ; son ticket « Leçon » s'ouvre aussitôt,
et un humain la garde, la fait réécrire ou la jette (Q121). D'ici là,
personne ne la reçoit.

Exemple : le constructeur de Piano Une Fois découvre que le navigateur
sans écran n'a pas de micro ; il note « Pour essayer un produit qui écoute,
le relecteur passe par le vrai Chrome et son faux micro », pour son étape.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from serge.db.store import append_event
from serge.memory.lessons import add_lesson

# À qui la leçon sera donnée, si un humain la garde.
POUR = ('moi', 'mon_etape', 'tout_serge')


def _portee(conn: sqlite3.Connection, invocation_id: str, pour: str) -> str:
    """``invocation:<id>``, ``etape:<id>`` ou ``global``. Une invocation
    hors étape qui vise « mon_etape » garde la leçon pour elle."""
    if pour == 'tout_serge':
        return 'global'
    if pour == 'mon_etape':
        row = conn.execute(
            'SELECT step_id FROM invocations WHERE id=?', (invocation_id,)
        ).fetchone()
        if row and row[0]:
            return f'etape:{row[0]}'
    return f'invocation:{invocation_id}'


def noter_une_lecon(
    conn: sqlite3.Connection,
    enonce: str,
    pour: str = 'moi',
    *,
    invocation_id: str,
    task_id: str = '',
) -> dict[str, Any]:
    """Note une leçon proposée par une invocation ; son ticket s'ouvre.

    Une leçon déjà connue (le même énoncé, proposée ou gardée) n'est pas
    notée deux fois. Pendant un essai, rien n'est noté : les leçons sont
    celles du vrai Serge.

    Returns:
        ``ok``, et ``lesson_id`` et ``pour`` (la portée) si elle est notée,
        ``deja`` si elle existait, ``essai`` pendant un essai, ou ``code``
        si elle est refusée.
    """
    from serge.interpreter.tasks import task_lane
    from serge.interpreter.triggers import notify_rows_written

    texte = ' '.join(str(enonce or '').split())
    if not texte:
        return {'ok': False, 'code': 'lecon_vide', 'rows': []}
    choix = str(pour or 'moi')
    if choix not in POUR:
        return {'ok': False, 'code': 'pour_inconnu', 'choix': list(POUR)}
    if task_id and task_lane(conn, task_id)[0]:
        return {'ok': True, 'essai': True, 'rows': []}
    deja = conn.execute(
        "SELECT id FROM lessons WHERE statement=? AND status!='deprecated'",
        (texte,),
    ).fetchone()
    if deja:
        return {'ok': True, 'deja': True, 'lesson_id': str(deja[0])}
    venture = conn.execute(
        "SELECT value FROM task_params WHERE task_id=? AND name='venture_id'",
        (task_id,),
    ).fetchone()
    venture_id = str(venture[0]) if venture else ''
    portee = _portee(conn, invocation_id, choix)
    lesson_id = add_lesson(conn, texte, scope=portee, created_by=invocation_id)
    conn.execute(
        'UPDATE lessons SET venture_id=? WHERE id=?', (venture_id, lesson_id)
    )
    append_event(
        conn,
        actor=invocation_id or 'serge',
        type='lecon.notee',
        venture_id=venture_id,
        payload={'lecon': lesson_id, 'pour': portee, 'task': task_id},
        rows=[('lessons', lesson_id)],
    )
    notify_rows_written(conn, 'lessons', [lesson_id], task_id)
    return {'ok': True, 'lesson_id': lesson_id, 'pour': portee}


def note_lesson(
    conn: sqlite3.Connection, _tool: str, args: dict[str, Any], inv: str
) -> dict[str, Any]:
    """L'outil « Noter une leçon » (capacité ``note_lesson``)."""
    return noter_une_lecon(
        conn,
        str(args.get('lesson') or ''),
        str(args.get('for') or 'moi'),
        invocation_id=inv,
        task_id=str(args.get('task_id') or ''),
    )
