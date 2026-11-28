#!/usr/bin/env python3
"""Projecteurs P3 Décisions : la liste des tickets et la carte d'un ticket."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from typing import Any

from serge.mc.proj_outils import apres_iso
from serge.text_ids import strip_ids
from serge.tickets import champs_carte, get_ticket
from serge.tickets.lifecycle import OPENISH
from serge.tickets.reponses import message_du_ticket
from serge.tickets.shared import TicketError
from serge.tickets.types import ticket_types


def _est_urgent(typ: str, etat: str, expiry: str, now: str) -> bool:
    # Même règle que project_urgents : un guichet qui expire dans le quart
    # d'heure.
    if etat not in OPENISH or not expiry or typ != 'GUICHET':
        return False
    return expiry < apres_iso(now, minutes=15)


def _boutons(spec: Any) -> list[str]:
    if not isinstance(spec, dict):
        return []
    return list(spec.get('buttons') or [])


def project_tickets(
    conn: sqlite3.Connection, policy: Mapping[str, Any], now: str
) -> dict[str, Any]:
    """Tous les tickets actifs, puis les 50 derniers tickets clos (P3).

    Args:
        conn: Connexion canon (lecture).
        policy: Policy (ignorée, uniformité).
        now: Maintenant ISO UTC (flag urgent).

    Returns:
        Dict {items: [{id, type, titre, etat, expiry_at, boutons,
        urgent}]} (filtres/recherche/tri côté client).
    """
    _ = policy
    types = ticket_types(conn)
    items = []
    for row in conn.execute(
        'SELECT id, type, title, state, expiry_at FROM tickets WHERE'
        " state IN ('DRAFT','OPEN','DISCUSSING') OR id IN"
        " (SELECT id FROM tickets WHERE state NOT IN ('DRAFT','OPEN','DISCUSSING')"
        ' ORDER BY updated_at DESC LIMIT 50) ORDER BY'
        " CASE state WHEN 'OPEN' THEN 0 WHEN 'DISCUSSING' THEN 1"
        " WHEN 'DRAFT' THEN 2 ELSE 3 END, updated_at DESC"
    ).fetchall():
        typ = str(row[1])
        etat = str(row[3])
        expiry = str(row[4])
        items.append(
            {
                'id': str(row[0]),
                'type': typ,
                'titre': strip_ids(str(row[2])),
                'etat': etat,
                'expiry_at': expiry,
                'boutons': _boutons(types.get(typ)),
                'urgent': _est_urgent(typ, etat, expiry, now),
            }
        )
    return {'items': items}


def _joint(
    conn: sqlite3.Connection, ticket: Mapping[str, Any]
) -> dict[str, Any] | None:
    """Le fichier joint au ticket : son adresse et s'il est une vidéo."""
    try:
        payload = json.loads(str(ticket.get('payload_json') or '{}'))
    except ValueError:
        return None
    fiche = (
        str(payload.get('_joint') or '') if isinstance(payload, dict) else ''
    )
    row = (
        conn.execute(
            'SELECT path_or_url FROM artifacts WHERE id=?', (fiche,)
        ).fetchone()
        if fiche
        else None
    )
    if row is None:
        return None
    return {
        'src': f'/owner/api/fichier?id={fiche}',
        'video': str(row[0]).lower().endswith('.mp4'),
    }


def project_carte(
    conn: sqlite3.Connection, ticket_id: str
) -> dict[str, Any] | None:
    """Carte §17 : champs registre + boutons + historique (P3).

    Args:
        conn: Connexion canon (lecture).
        ticket_id: Ticket visé.

    Returns:
        Dict carte ou None si ticket inconnu (endpoint 404).
    """
    try:
        ticket = get_ticket(conn, ticket_id)
    except TicketError:
        return None
    spec = ticket_types(conn).get(str(ticket.get('type')), {})
    if not isinstance(spec, dict):
        spec = {}
    try:
        raw = json.loads(ticket.get('versions_json') or '[]')
    except ValueError:
        raw = []
    versions = []
    if isinstance(raw, list):
        for entry in raw:
            if isinstance(entry, dict):
                versions.append(
                    {
                        'n': entry.get('n'),
                        'note': entry.get('note'),
                        'at': entry.get('at'),
                    }
                )
    return {
        'ticket': {
            'id': ticket_id,
            'type': str(ticket.get('type')),
            'titre': strip_ids(str(ticket.get('title'))),
            'etat': str(ticket.get('state')),
            'expiry_at': str(ticket.get('expiry_at')),
            'defaut': str(ticket.get('default_action') or ''),
            'defaut_detail': str(spec.get('default_detail') or ''),
        },
        # Le message dont parle le ticket : « Ma réponse » s'ouvre avec.
        'message': message_du_ticket(conn, ticket_id),
        'champs': [
            {'titre': cle, 'texte': strip_ids(texte)}
            for cle, texte in champs_carte(ticket, spec)
        ],
        # Le fichier joint au ticket (sa vidéo), servi à un owner.
        'joint': _joint(conn, ticket),
        'boutons': _boutons(spec)
        if ticket.get('state') in {'OPEN', 'DISCUSSING'}
        else [],
        'events': [
            {
                'ts': str(event.get('ts')),
                'acteur': str(event.get('actor')),
                'kind': str(event.get('kind')),
                **(
                    {
                        'message': json.loads(
                            event.get('payload_json') or '{}'
                        )['message']
                    }
                    if json.loads(event.get('payload_json') or '{}').get(
                        'message'
                    )
                    else {}
                ),
            }
            for event in ticket.get('events') or []
        ],
        'versions': versions,
    }
