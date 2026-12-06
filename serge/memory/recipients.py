#!/usr/bin/env python3
"""À qui va une leçon, et le plafond de leçons par invocation (décision
Q140).

Une leçon est proposée avec ses destinataires : une ou plusieurs
invocations (``lesson_recipients``). Une astuce technique va au seul
monteur ; une leçon plus large, à toutes les invocations qu'elle concerne.
Elle peut remplacer des leçons déjà là (``lessons.replaces``). Son ticket
« Leçon » s'ouvre ; elle n'est donnée à personne tant qu'un humain ne l'a
pas gardée.

Quand un humain la garde, chacune de ses invocations la reçoit ; les
leçons qu'elle remplace sont écartées ; et une invocation qui en a plus
que le plafond (réglage ``lecons.par_invocation``, 5 au départ) perd la
plus ancienne. Une leçon que plus personne ne reçoit est écartée.

Exemple : le monteur a 5 leçons ; « Tirer les leçons d'un épisode »
propose une 6e pour lui et le relecteur, en reprenant l'essentiel de la
plus ancienne du monteur, qui partira. Clem la garde : le monteur en a de
nouveau 5, le relecteur une de plus.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from serge.db.store import append_event, utcnow
from serge.memory.lessons import add_lesson
from serge.memory.notes import close_episode, read_episode, take_note

# Le réglage général du plafond (page Policy).
PLAFOND = 'lecons.par_invocation'

_GARDEES = (
    'FROM lesson_recipients r JOIN lessons l ON l.id=r.lesson_id'
    " WHERE r.invocation_id=? AND r.kept_at<>'' AND l.status='active'"
)


def _ids(raw: Any) -> list[str]:
    """Une liste de numéros, donnée en liste ou en texte (virgules, lignes),
    sans doublon, dans l'ordre."""
    items = raw if isinstance(raw, list) else str(raw or '').split(',')
    out: list[str] = []
    for item in items:
        for part in str(item).splitlines():
            ident = part.strip()
            if ident and ident not in out:
                out.append(ident)
    return out


def plafond(conn: sqlite3.Connection) -> int:
    """Le nombre maximum de leçons gardées par invocation."""
    from serge.policy_store import setting_value

    return max(1, int(setting_value(conn, PLAFOND) or 5))


def kept_for(conn: sqlite3.Connection, invocation_id: str) -> list[str]:
    """Les leçons gardées qu'elle reçoit, la plus récente d'abord."""
    return [
        str(r[0])
        for r in conn.execute(
            f'SELECT l.statement {_GARDEES}'
            ' ORDER BY r.kept_at DESC, r.rowid DESC',
            (invocation_id,),
        )
    ]


def _maximum(conn: sqlite3.Connection, inv: str, task_id: str) -> int:
    """Combien de leçons une tâche peut proposer : ``lecons_max`` de la
    tâche (un ménage lancé à la main), sinon le réglage de l'invocation."""
    from serge.interpreter.settings import load_settings

    row = conn.execute(
        "SELECT value FROM task_params WHERE task_id=? AND name='lecons_max'",
        (task_id,),
    ).fetchone()
    valeur = str(row[0]) if row else load_settings(conn, inv).get('lecons_max')
    return int(valeur or 1)


def propose_lesson(
    conn: sqlite3.Connection, _tool: str, args: dict[str, Any], inv: str
) -> dict[str, Any]:
    """L'outil « Proposer une leçon » (capacité ``propose_lesson``).

    Returns:
        ``ok`` et ``lesson_id`` si elle est proposée, ``deja`` si elle
        existe, ``essai`` pendant un essai, ou ``code`` (et ce qui ne va
        pas) si elle est refusée.
    """
    from serge.interpreter.tasks import task_lane
    from serge.interpreter.triggers import notify_rows_written

    texte = ' '.join(str(args.get('lesson') or '').split())
    pour, remplace = _ids(args.get('for')), _ids(args.get('replaces'))
    if not texte or not pour:
        return {'ok': False, 'code': 'lecon_et_destinataires_requis'}
    connues = {
        str(r[0])
        for r in conn.execute(
            "SELECT id FROM invocations WHERE type='llm' AND deleted_at=''"
        )
    }
    inconnues = [p for p in pour if p not in connues]
    if inconnues:
        return {
            'ok': False,
            'code': 'destinataire_inconnu',
            'inconnus': inconnues,
            'aide': 'Un destinataire est le numéro d’une invocation LLM, tel'
            ' que « L’épisode » ou « Les leçons de chaque invocation » le'
            ' donne.',
        }
    vivantes = {
        str(r[0])
        for r in conn.execute(
            "SELECT id FROM lessons WHERE status<>'deprecated'"
        )
    }
    if absentes := [r for r in remplace if r not in vivantes]:
        return {
            'ok': False,
            'code': 'lecon_a_remplacer_inconnue',
            'ids': absentes,
        }
    task_id = str(args.get('task_id') or '')
    if not task_id:
        return {'ok': False, 'code': 'tache_requise'}
    if task_lane(conn, task_id)[0]:
        return {'ok': True, 'essai': True}
    deja = conn.execute(
        "SELECT id FROM lessons WHERE statement=? AND status<>'deprecated'",
        (texte,),
    ).fetchone()
    if deja:
        return {'ok': True, 'deja': True, 'lesson_id': str(deja[0])}
    maximum = _maximum(conn, inv, task_id)
    faites = conn.execute(
        'SELECT COUNT(*) FROM lessons WHERE task_id=?', (task_id,)
    ).fetchone()[0]
    if int(faites) >= maximum:
        return {'ok': False, 'code': 'trop_de_lecons', 'maximum': maximum}
    venture = conn.execute(
        "SELECT value FROM task_params WHERE task_id=? AND name='venture_id'",
        (task_id,),
    ).fetchone()
    lesson_id = add_lesson(conn, texte, scope='', created_by=inv)
    conn.execute(
        'UPDATE lessons SET venture_id=?, task_id=?, replaces=? WHERE id=?',
        (
            str(venture[0]) if venture else '',
            task_id,
            '\n'.join(remplace),
            lesson_id,
        ),
    )
    conn.executemany(
        'INSERT INTO lesson_recipients(lesson_id, invocation_id) VALUES(?,?)',
        [(lesson_id, p) for p in pour],
    )
    append_event(
        conn,
        actor=inv or 'serge',
        type='lecon.proposee',
        payload={'lecon': lesson_id, 'pour': pour, 'remplace': remplace},
        rows=[('lessons', lesson_id)],
    )
    notify_rows_written(conn, 'lessons', [lesson_id], task_id)
    return {'ok': True, 'lesson_id': lesson_id, 'pour': pour}


def read_lessons(
    conn: sqlite3.Connection, _tool: str, _args: dict[str, Any], _inv: str
) -> dict[str, Any]:
    """« Les leçons de chaque invocation » (capacité ``read_lessons``) :
    chaque invocation LLM, son étape et ses leçons gardées, de la plus
    ancienne (la prochaine à partir) à la plus récente ; puis les leçons
    proposées qui attendent un humain, et les anciennes leçons sans
    destinataire."""
    par: dict[str, list[dict[str, str]]] = {}
    for inv, ident, enonce in conn.execute(
        'SELECT r.invocation_id, l.id, l.statement FROM lesson_recipients r'
        " JOIN lessons l ON l.id=r.lesson_id WHERE r.kept_at<>''"
        " AND l.status='active' ORDER BY r.invocation_id, r.kept_at, r.rowid"
    ):
        par.setdefault(str(inv), []).append(
            {'id': str(ident), 'lecon': str(enonce)}
        )
    invocations = [
        {
            'invocation': str(ident),
            'titre': str(titre),
            'etape': str(etape),
            'lecons': par.get(str(ident), []),
        }
        for ident, titre, etape in conn.execute(
            "SELECT id, title, step_id FROM invocations WHERE type='llm'"
            " AND deleted_at='' ORDER BY step_id, id"
        )
    ]
    attente = conn.execute(
        "SELECT l.id, l.statement, group_concat(r.invocation_id, ', ')"
        ' FROM lessons l JOIN lesson_recipients r ON r.lesson_id=l.id'
        " WHERE l.status='candidate' GROUP BY l.id ORDER BY l.created_at"
    ).fetchall()
    anciennes = conn.execute(
        "SELECT id, statement, scope FROM lessons WHERE status='active'"
        ' AND NOT EXISTS (SELECT 1 FROM lesson_recipients r'
        ' WHERE r.lesson_id=lessons.id) ORDER BY created_at'
    ).fetchall()
    return {
        'ok': True,
        'plafond_par_invocation': plafond(conn),
        'invocations': invocations,
        'proposees_en_attente': [
            {'id': str(i), 'lecon': str(s), 'pour': str(p)}
            for i, s, p in attente
        ],
        'anciennes_sans_destinataire': [
            {'id': str(i), 'lecon': str(s), 'ancienne_portee': str(p)}
            for i, s, p in anciennes
        ],
    }


def read_lesson_card(
    conn: sqlite3.Connection, _tool: str, args: dict[str, Any], _inv: str
) -> dict[str, Any]:
    """« La leçon et ses destinataires » (capacité ``read_lesson_card``) :
    la leçon, chacune de ses invocations avec ce qu'elle a déjà et ce qui
    partirait, ce qu'elle remplace et qui la propose. Pour le ticket
    « Leçon » et pour la réécrire."""
    ident = str(args.get('lesson_id') or '')
    row = conn.execute(
        'SELECT statement, replaces, created_by, scope FROM lessons'
        ' WHERE id=?',
        (ident,),
    ).fetchone()
    if row is None:
        return {'ok': False, 'code': 'lecon_inconnue', 'rows': []}
    maxi = plafond(conn)
    remplacees = _ids(row[1])
    pour = []
    for (inv,) in conn.execute(
        'SELECT invocation_id FROM lesson_recipients WHERE lesson_id=?'
        ' ORDER BY rowid',
        (ident,),
    ):
        deja = [
            (str(i), str(e))
            for i, e in conn.execute(
                f'SELECT l.id, l.statement {_GARDEES}'
                ' ORDER BY r.kept_at, r.rowid',
                (inv,),
            )
            if str(i) not in remplacees and str(i) != ident
        ]
        ligne = f'{inv} (a déjà {len(deja)} leçon(s) sur {maxi})'
        if len(deja) >= maxi:
            ligne += f' ; partirait : « {deja[0][1]} »'
        pour.append(ligne)
    remplace = []
    for vieille in remplacees:
        enonce = conn.execute(
            'SELECT statement FROM lessons WHERE id=?', (vieille,)
        ).fetchone()
        remplace.append(f'« {enonce[0] if enonce else "?"} » ({vieille})')
    carte = {
        'lecon': str(row[0]),
        'pour': '\n'.join(pour) or f'ancienne portée : {row[3]}',
        'remplace': '\n'.join(remplace),
        'proposee_par': str(row[2]),
    }
    return {'ok': True, 'rows': [carte]}


def keep_lesson(
    conn: sqlite3.Connection, _tool: str, args: dict[str, Any], _inv: str
) -> dict[str, Any]:
    """Ce que fait « Garder » (capacité ``keep_lesson``), une fois la leçon
    passée à « gardée » : ses invocations la reçoivent, ce qu'elle remplace
    est écarté, et chaque invocation garde ses ``plafond`` leçons les plus
    récentes."""
    ident = str(args.get('lesson_id') or '')
    row = conn.execute(
        'SELECT status, replaces FROM lessons WHERE id=?', (ident,)
    ).fetchone()
    if row is None or str(row[0]) != 'active':
        return {'ok': False, 'code': 'lecon_pas_gardee'}
    moment = utcnow()
    conn.execute(
        'UPDATE lesson_recipients SET kept_at=? WHERE lesson_id=?'
        " AND kept_at=''",
        (moment, ident),
    )
    ecartees = [r for r in _ids(row[1]) if r != ident]
    maxi = plafond(conn)
    retirees: list[tuple[str, str]] = []
    for (inv,) in conn.execute(
        'SELECT invocation_id FROM lesson_recipients WHERE lesson_id=?',
        (ident,),
    ).fetchall():
        gardees = [
            str(r[0])
            for r in conn.execute(
                f'SELECT l.id {_GARDEES} ORDER BY r.kept_at DESC, r.rowid DESC',
                (inv,),
            )
            if str(r[0]) not in ecartees
        ]
        for vieille in gardees[maxi:]:
            conn.execute(
                'DELETE FROM lesson_recipients WHERE lesson_id=?'
                ' AND invocation_id=?',
                (vieille, inv),
            )
            retirees.append((str(inv), vieille))
    orphelines = [
        v
        for v in {v for _, v in retirees}
        if not conn.execute(
            'SELECT 1 FROM lesson_recipients WHERE lesson_id=?', (v,)
        ).fetchone()
    ]
    for vieille in [*ecartees, *orphelines]:
        conn.execute(
            "UPDATE lessons SET status='deprecated', updated_at=?"
            " WHERE id=? AND status<>'deprecated'",
            (moment, vieille),
        )
    append_event(
        conn,
        actor='serge',
        type='lecon.gardee',
        payload={
            'lecon': ident,
            'remplacees': ecartees,
            'retirees': [f'{v} ({i})' for i, v in retirees],
        },
        rows=[('lessons', ident)],
    )
    return {'ok': True, 'remplacees': ecartees, 'retirees': len(retirees)}


# Les gestes des notes et des leçons, pour l'interpréteur (tools.py).
RUNNERS_MEMOIRE = {
    'take_note': take_note,
    'read_episode': read_episode,
    'close_episode': close_episode,
    'propose_lesson': propose_lesson,
    'read_lessons': read_lessons,
    'read_lesson_card': read_lesson_card,
    'keep_lesson': keep_lesson,
}
