#!/usr/bin/env python3
"""Les notes prises à chaud et les épisodes (décision Q140).

Pendant son travail, une invocation note ce qui l'a fait galérer, une
astuce qui a marché, un piège (« Prendre une note »). Personne ne valide
une note. Elle appartient à l'épisode de l'invocation : une grande étape du
travail (le POC, une vidéo…), réglée en base (``episodes``,
``episode_members``). À la fin de l'épisode, une invocation relit toutes
ses notes et en tire des leçons, avec du recul ; les notes sont alors
closes (``concluded_by``).

Exemple : au 1er passage, le monteur note « les débuts de scène écrits à la
main se décalent quand la voix change » ; au 2e passage, il relit sa note
dans son prompt ; quand la vidéo est validée, la note devient une leçon pour
lui seul.
"""

from __future__ import annotations

import sqlite3
import uuid
from typing import Any

from serge.db.store import append_event, utcnow

_ACTIF = "e.deleted_at=''"


def episode_of(conn: sqlite3.Connection, invocation_id: str) -> str:
    """L'épisode d'une invocation : celui qui la nomme, sinon celui de son
    étape, sinon l'épisode par défaut (``''`` s'il n'y en a pas)."""
    for sql in (
        'SELECT m.episode_id FROM episode_members m JOIN episodes e'
        f' ON e.id=m.episode_id AND {_ACTIF} WHERE m.invocation_id=?',
        'SELECT m.episode_id FROM episode_members m JOIN episodes e'
        f' ON e.id=m.episode_id AND {_ACTIF} JOIN invocations i'
        " ON i.step_id=m.step_id AND m.step_id<>'' WHERE i.id=?",
        f'SELECT e.id FROM episodes e WHERE e.is_default=1 AND {_ACTIF}'
        ' AND ? IS NOT NULL',
    ):
        row = conn.execute(f'{sql} ORDER BY 1 LIMIT 1', (invocation_id,))
        found = row.fetchone()
        if found:
            return str(found[0])
    return ''


def task_venture(conn: sqlite3.Connection, task_id: str) -> str:
    """Le business d'une tâche (``''`` hors business)."""
    row = conn.execute(
        "SELECT value FROM task_params WHERE task_id=? AND name='venture_id'",
        (task_id,),
    ).fetchone()
    return str(row[0]) if row else ''


def take_note(
    conn: sqlite3.Connection, _tool: str, args: dict[str, Any], inv: str
) -> dict[str, Any]:
    """L'outil « Prendre une note » (capacité ``take_note``).

    Pendant un essai, rien n'est noté : les notes sont celles du vrai Serge.

    Returns:
        ``ok``, ``note_id`` et ``episode``, ``essai`` pendant un essai, ou
        ``code`` si la note est vide.
    """
    from serge.interpreter.tasks import task_lane

    texte = str(args.get('note') or '').strip()
    if not texte:
        return {'ok': False, 'code': 'note_vide'}
    task_id = str(args.get('task_id') or '')
    if task_id and task_lane(conn, task_id)[0]:
        return {'ok': True, 'essai': True}
    venture_id = task_venture(conn, task_id)
    episode = episode_of(conn, inv)
    note_id = f'note_{uuid.uuid4().hex[:12]}'
    conn.execute(
        'INSERT INTO notes(id, invocation_id, task_id, venture_id,'
        ' episode_id, text, created_at) VALUES(?,?,?,?,?,?,?)',
        (note_id, inv, task_id, venture_id, episode, texte, utcnow()),
    )
    append_event(
        conn,
        actor=inv or 'serge',
        type='note.prise',
        venture_id=venture_id,
        payload={'note': note_id, 'episode': episode, 'task': task_id},
        rows=[('notes', note_id)],
    )
    return {'ok': True, 'note_id': note_id, 'episode': episode}


def own_notes(
    conn: sqlite3.Connection, invocation_id: str, venture_id: str, limit: int
) -> list[str]:
    """Ses notes de l'épisode en cours sur ce business, les plus récentes
    (``limit`` au plus), dans l'ordre où elles ont été prises."""
    rows = conn.execute(
        'SELECT text FROM notes WHERE invocation_id=? AND venture_id=?'
        " AND concluded_by='' ORDER BY created_at DESC, rowid DESC LIMIT ?",
        (invocation_id, venture_id, limit),
    ).fetchall()
    return [str(r[0]) for r in reversed(rows)]


def _filtre(
    episode: str, venture: str, table: str = 'n.'
) -> tuple[str, list[str]]:
    """Les notes ouvertes d'un épisode (tous si vide), sur un business (tous
    si vide)."""
    clauses, args = [f"{table}concluded_by=''"], []
    if episode:
        clauses.append(f'{table}episode_id=?')
        args.append(episode)
    if venture:
        clauses.append(f'{table}venture_id=?')
        args.append(venture)
    return ' AND '.join(clauses), args


def read_episode(
    conn: sqlite3.Connection, _tool: str, args: dict[str, Any], _inv: str
) -> dict[str, Any]:
    """« L'épisode » (capacité ``read_episode``) : l'épisode, ses
    invocations et leur rôle, combien de fois chacune a travaillé, et
    toutes les notes encore ouvertes, dans l'ordre.

    ``episode_id`` vide : toutes les notes ouvertes du business (un
    business arrêté). ``venture_id`` vide : celles de tous les business.
    ``nombre_de_notes`` dit au lien suivant s'il y a de quoi tirer des
    leçons.
    """
    episode = str(args.get('episode_id') or '')
    venture = str(args.get('venture_id') or '')
    if not episode and not venture:
        return {
            'ok': False,
            'code': 'episode_ou_business_requis',
            'nombre_de_notes': 0,
        }
    where, binds = _filtre(episode, venture)
    notes = conn.execute(
        'SELECT n.created_at, n.invocation_id, n.text FROM notes n'
        f' WHERE {where} ORDER BY n.created_at, n.rowid',
        binds,
    ).fetchall()
    fiche = conn.execute(
        'SELECT title, description FROM episodes WHERE id=?', (episode,)
    ).fetchone()
    if episode:
        membres = [
            str(r[0])
            for r in conn.execute(
                "SELECT id FROM invocations WHERE type='llm'"
                " AND deleted_at='' ORDER BY step_id, id"
            )
            if episode_of(conn, str(r[0])) == episode
        ]
    else:
        membres = sorted({str(n[1]) for n in notes})
    depuis = str(notes[0][0]) if notes else utcnow()
    invocations = []
    for ident in membres:
        row = conn.execute(
            'SELECT title, role FROM invocations WHERE id=?', (ident,)
        ).fetchone()
        taches = conn.execute(
            'SELECT COUNT(*), SUM(t.status=?) FROM tasks t WHERE'
            ' t.invocation_id=? AND t.created_at>=? AND (?=? OR EXISTS'
            ' (SELECT 1 FROM task_params p WHERE p.task_id=t.id'
            " AND p.name='venture_id' AND p.value=?))",
            ('failed', ident, depuis, venture, '', venture),
        ).fetchone()
        invocations.append(
            {
                'invocation': ident,
                'titre': str(row[0]) if row else '',
                'role': str(row[1]) if row else '',
                'taches_depuis_la_1re_note': int(taches[0] or 0),
                'en_echec': int(taches[1] or 0),
            }
        )
    return {
        'ok': True,
        'episode': {
            'id': episode,
            'titre': str(fiche[0]) if fiche else '',
            'description': str(fiche[1]) if fiche else '',
        },
        'invocations': invocations,
        'nombre_de_notes': len(notes),
        'notes': [
            {'date': str(d)[:16], 'qui': str(q), 'note': str(t)}
            for d, q, t in notes
        ],
    }


def close_episode(
    conn: sqlite3.Connection, _tool: str, args: dict[str, Any], _inv: str
) -> dict[str, Any]:
    """Clôt les notes relues (capacité ``close_episode``) : celles de
    l'épisode et du business prises avant que la tâche qui a tiré les
    leçons (la tâche mère) ne commence. Une note prise pendant ce temps
    reste ouverte, pour la fois suivante."""
    task_id = str(args.get('task_id') or '')
    if not task_id:
        return {'ok': False, 'code': 'tache_requise'}
    mere = conn.execute(
        'SELECT p.id, p.started_at FROM tasks t JOIN tasks p'
        ' ON p.id=t.parent_id WHERE t.id=?',
        (task_id,),
    ).fetchone()
    par, avant = (str(mere[0]), str(mere[1])) if mere else (task_id, '')
    where, binds = _filtre(
        str(args.get('episode_id') or ''),
        str(args.get('venture_id') or ''),
        '',
    )
    cursor = conn.execute(
        f'UPDATE notes SET concluded_by=? WHERE {where} AND created_at<=?',
        (par, *binds, avant or utcnow()),
    )
    return {'ok': True, 'notes_closes': cursor.rowcount}
