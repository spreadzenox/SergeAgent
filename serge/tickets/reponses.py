#!/usr/bin/env python3
"""Une réponse à un ticket réveille le pipeline (décision Q85).

Chaque réponse (un bouton sur Discord ou dans Mission Control, un texte
saisi, ou la décision par défaut à l'expiration) est une ligne de
``ticket_answers``, avec ce dont parle le ticket. Les déclencheurs « une
ligne est écrite » de cette table, réglés en base, réveillent les
invocations qui doivent réagir : par exemple, « Envoyer le brouillon »
relance l'envoi qui attendait. Le code ne connaît aucune de ces
invocations.
"""

from __future__ import annotations

import sqlite3

from serge.horloge import iso_utc
from serge.interpreter.rules import safe_name
from serge.tickets.shared import new_id


def message_du_ticket(
    conn: sqlite3.Connection, ticket_id: str
) -> dict[str, str]:
    """Le message dont parle un ticket : ``{texte, objet}``, ou ``{}``.

    Un ticket porte sur un message quand sa ligne a un texte (``body``),
    par exemple un envoi qui attend un humain. « Ma réponse » s'ouvre avec
    ce texte et cet objet, à modifier.
    """
    ref = conn.execute(
        'SELECT ref_table, ref_id FROM tickets WHERE id=?', (ticket_id,)
    ).fetchone()
    if ref is None or not ref[0]:
        return {}
    colonnes = {
        str(r[0])
        for r in conn.execute(
            'SELECT name FROM pragma_table_info(?)', (str(ref[0]),)
        ).fetchall()
    }
    # Une ligne sans identifiant ni texte n'est pas un message (le passage
    # d'un lien, par exemple).
    if not {'id', 'body'} <= colonnes:
        return {}
    cursor = conn.execute(
        f'SELECT * FROM "{safe_name(str(ref[0]))}" WHERE id=?', (ref[1],)
    )
    found = cursor.fetchone()
    if found is None:
        return {}
    ligne = dict(zip([d[0] for d in cursor.description], found, strict=True))
    return {
        'texte': str(ligne.get('body') or ''),
        'objet': str(ligne.get('subject') or ''),
    }


def noter_reponse(
    conn: sqlite3.Connection,
    ticket_id: str,
    acte: str,
    texte: str,
    par: str,
    objet: str = '',
) -> str:
    """Écrit la réponse et réveille ses déclencheurs ; rend son id.

    Args:
        ticket_id: Le ticket.
        acte: Le bouton (``envoyer_brouillon``…), ou la décision par défaut
            du type de ticket pour une expiration.
        texte: Le texte saisi (une réponse, des consignes), ou ``''``.
        par: Qui a répondu (``discord:<id>``, ``owner``, ``serge``).
        objet: L'objet saisi avec le texte (une réponse par e-mail) ; vide,
            celui du message dont parle le ticket est gardé.
    """
    from serge.interpreter.triggers import notify_rows_written

    row = conn.execute(
        'SELECT type, ref_table, ref_id, venture_id, contact_id, question,'
        ' trial, task_id FROM tickets WHERE id=?',
        (ticket_id,),
    ).fetchone()
    if row is None:
        return ''
    ident = new_id('ta')
    kind, ref_table, ref_id, venture, contact, question = map(str, row[:6])
    objet = objet.strip() or message_du_ticket(conn, ticket_id).get(
        'objet', ''
    )
    conn.execute(
        'INSERT INTO ticket_answers(id, ticket_id, ticket_type, acte, text,'
        ' subject, answered_by, ref_table, ref_id, venture_id, contact_id,'
        ' question, created_at, trial) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (
            ident,
            ticket_id,
            kind,
            acte,
            texte,
            objet,
            par,
            ref_table,
            ref_id,
            venture,
            contact,
            question,
            iso_utc(),
            int(row[6] or 0),
        ),
    )
    # La suite d'une réponse est la suite de la tâche qui a ouvert le
    # ticket : même couloir, même chaîne (« Repartir d'ici » la retrouve).
    notify_rows_written(
        conn, 'ticket_answers', [ident], from_task=str(row[7] or '')
    )
    if ref_table == 'tasks' and ref_id and acte == 'relancer':
        # « Relancer » une tâche échouée (décision Q142).
        from serge.interpreter.echec import relancer

        relancer(conn, ticket_id, ref_id)
    elif ref_table == 'tasks' and ref_id:
        _degeler(conn, ticket_id, ref_id, acte, texte)
    return ident


# Ce que dit à la tâche une réponse sans texte.
SANS_TEXTE = {
    'faire_sans': 'fais sans : continue sans ce que tu demandais, au mieux,'
    ' et dis dans ta réponse ce qui manque',
    # « Appeler un humain » (serge/aide_humaine.py) : cette fois, la tâche
    # doit rappeler le même outil au même blocage.
    'pret': 'un humain est prêt : refais ton parcours ; au même blocage,'
    ' rappelle le même outil, et l’humain le résoudra pendant que tu'
    ' attends',
}


def _degeler(
    conn: sqlite3.Connection,
    ticket_id: str,
    task_id: str,
    acte: str,
    texte: str,
) -> None:
    """Une tâche gelée par sa demande repart, avec la réponse de Julien.

    Exemple de ce que le modèle lit ensuite : « Ta demande : une adresse de
    contact. Réponse de Julien : fais sans : continue sans… ».
    """
    import json

    from serge.db.store import append_event
    from serge.interpreter.tasks import thaw_task

    row = conn.execute(
        'SELECT payload_json FROM tickets WHERE id=?', (ticket_id,)
    ).fetchone()
    try:
        charge = json.loads(row[0] or '{}') if row else {}
    except ValueError:
        charge = {}
    demande = str(charge.get('en_bref') or charge.get('demande') or '')
    reponse = texte.strip() or SANS_TEXTE.get(acte, f'« {acte} »')
    if acte == 'faire_sans' and texte.strip():
        reponse = f'{SANS_TEXTE[acte]}. {texte.strip()}'
    suite = '' if acte == 'pret' else '\nNe redemande pas la même chose.'
    if thaw_task(
        conn,
        task_id,
        f'Ta demande : {demande}\nRéponse de Julien : {reponse}{suite}',
    ):
        append_event(
            conn,
            actor='ticket',
            type='task.thawed',
            payload={'task': task_id, 'ticket': ticket_id, 'acte': acte},
        )
