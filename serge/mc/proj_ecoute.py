#!/usr/bin/env python3
"""Projection de la page Écoute : la première étape de chaque pipeline.

Le B2B cherche des idées pour des entreprises (``listen_*``), le B2C pour
des particuliers (``b2c_*``, décision Q131). Pour chacun : ses boutons
(dont celui qui lance un cycle, avec l'idée qu'un humain suggère), son
dernier cycle et ses idées candidates ou choisies.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from typing import Any

from serge.interpreter.rules import quota_usage
from serge.interpreter.triggers import trigger_refusal
from serge.mc.proj_etape import lister_invocations

# Les tables du cycle de chaque pipeline (les cycles, les pages, les
# preuves), et les statuts d'une idée candidate ou choisie.
CYCLES = {
    'b2b': (
        'listen_cycles',
        'listen_docs',
        'venture_sources',
        ('CANDIDATE', 'POC_SELECTED'),
    ),
    'b2c': (
        'b2c_cycles',
        'b2c_pages',
        'b2c_idea_sources',
        ('B2C_CANDIDATE', 'B2C_SELECTED'),
    ),
}


def premiere_etape(conn: sqlite3.Connection, pipeline: str) -> str:
    """La première étape d'un pipeline, ou ``''``."""
    row = conn.execute(
        'SELECT id FROM pipeline_steps WHERE pipeline_id=?'
        ' ORDER BY rang, id LIMIT 1',
        (pipeline,),
    ).fetchone()
    return str(row[0]) if row else ''


def boutons_de_etape(
    conn: sqlite3.Connection, etape: str
) -> list[dict[str, Any]]:
    """Les déclencheurs « bouton » des invocations d'une étape.

    Chaque bouton dit quels champs du formulaire il transmet (paramètres
    de source ``form``) et ses cases à cocher (``form_case``), la question
    posée avant de le lancer, et où en sont les quotas dont il dépend.
    Exemple : ``{id, titre, champs: ['guide'], cases: [], conditions:
    [{texte: 'Places de test occupées', occupe: 2, max: 3}], refus: '',
    couloir: ''}`` (``trial`` : un bouton qui lance un essai).
    """
    boutons = []
    for trig_id, titre, inv_id, inv_titre, confirmer, couloir in conn.execute(
        'SELECT t.id, t.title, t.invocation_id, i.title, t.confirm_text, t.lane'
        ' FROM triggers t JOIN invocations i ON i.id=t.invocation_id'
        " WHERE t.event='button' AND t.enabled=1 AND t.deleted_at=''"
        " AND i.step_id=? AND i.deleted_at=''"
        # Un bouton qui attend un business est sur la fiche du business.
        ' AND t.id NOT IN (SELECT trigger_id FROM trigger_params'
        " WHERE source='form' AND value='venture_id') ORDER BY t.id",
        (etape,),
    ).fetchall():
        champs = [
            str(r[0])
            for r in conn.execute(
                'SELECT value FROM trigger_params WHERE trigger_id=?'
                " AND source='form' ORDER BY param_name",
                (trig_id,),
            ).fetchall()
        ]
        cases = [
            str(r[0])
            for r in conn.execute(
                'SELECT value FROM trigger_params WHERE trigger_id=?'
                " AND source='form_case' ORDER BY param_name",
                (trig_id,),
            ).fetchall()
        ]
        conditions = []
        for (quota,) in conn.execute(
            'SELECT quota_id FROM trigger_conditions WHERE trigger_id=?'
            ' ORDER BY quota_id',
            (trig_id,),
        ).fetchall():
            usage = quota_usage(conn, str(quota))
            if usage is not None:
                conditions.append(
                    {'texte': usage[2], 'occupe': usage[0], 'max': usage[1]}
                )
        boutons.append(
            {
                'id': str(trig_id),
                'titre': str(titre or trig_id),
                'invocation': str(inv_id),
                'invocation_titre': str(inv_titre or inv_id),
                'champs': champs,
                'cases': cases,
                'confirmer': str(confirmer or ''),
                'conditions': conditions,
                'refus': trigger_refusal(conn, str(trig_id)),
                'couloir': str(couloir or ''),
            }
        )
    return boutons


def _dernier_cycle(
    conn: sqlite3.Connection, pipeline: str
) -> dict[str, Any] | None:
    """Le dernier cycle d'un pipeline : ses pages par étiquette, ses
    idées, sa note.

    Le cycle d'un essai n'est pas ici : il se suit sur la page Système
    (« L'essai total »)."""
    cycles, pages, sources, statuts = CYCLES[pipeline]
    row = conn.execute(
        'SELECT id, guide, status, created_at, finished_at, choice_note'
        f' FROM {cycles} WHERE trial=0'
        ' ORDER BY created_at DESC, rowid DESC LIMIT 1'
    ).fetchone()
    if row is None:
        return None
    ident = str(row[0])
    par_label = {
        str(label or 'pas encore triée'): int(n)
        for label, n in conn.execute(
            f'SELECT label, COUNT(*) FROM {pages} WHERE cycle_id=?'
            ' GROUP BY label ORDER BY label',
            (ident,),
        ).fetchall()
    }
    fiches = [
        {'id': str(v), 'titre': str(n), 'statut': str(s)}
        for v, n, s in conn.execute(
            f'SELECT DISTINCT v.id, v.name, v.lifecycle FROM {sources} s'
            ' JOIN ventures v ON v.id=s.venture_id'
            f' WHERE s.cycle_id=? AND v.lifecycle IN (?, ?)'
            ' ORDER BY v.created_at',
            (ident, *statuts),
        ).fetchall()
    ]
    return {
        'id': ident,
        'guide': str(row[1]),
        'status': str(row[2]),
        'debut': str(row[3]),
        'fin': str(row[4]),
        'note': str(row[5]),
        'pages': par_label,
        'fiches': fiches,
    }


def _candidates(
    conn: sqlite3.Connection, pipeline: str
) -> list[dict[str, str]]:
    """Les idées candidates ou choisies d'un pipeline, les plus récentes
    d'abord."""
    statuts = CYCLES[pipeline][3]
    return [
        {
            'id': str(r[0]),
            'title': str(r[1]),
            'status': str(r[2]),
            'raison': str(r[3] or ''),
        }
        for r in conn.execute(
            'SELECT id, name, lifecycle, choice_reason FROM ventures'
            ' WHERE lifecycle IN (?, ?) AND trial=0'
            ' ORDER BY updated_at DESC LIMIT 100',
            statuts,
        ).fetchall()
    ]


def _flux(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Les flux suivis : pages ramenées, pages utiles, dernière lecture."""
    return [
        {
            'id': str(ident),
            'url': str(url),
            'titre': str(titre or url),
            'actif': bool(actif),
            'ajoute_par': str(par),
            'lu': str(lu),
            'pages': int(pages),
            'utiles': int(utiles),
        }
        for ident, url, titre, actif, par, lu, pages, utiles in conn.execute(
            'SELECT f.id, f.url, f.title, f.active, f.added_by,'
            ' f.last_read_at, COUNT(d.id), COALESCE(SUM(d.label IN'
            " ('besoin_nouveau', 'preuve', 'enrichit')), 0)"
            ' FROM listen_feeds f LEFT JOIN listen_docs d ON d.feed_id=f.id'
            ' GROUP BY f.id ORDER BY f.created_at, f.id'
        ).fetchall()
    ]


def project_ecoute(
    conn: sqlite3.Connection, policy: Mapping[str, Any], now_iso: str
) -> dict[str, Any]:
    """La première étape de chaque pipeline : boutons, dernier cycle,
    idées, invocations ; et les flux RSS du B2B.

    Returns:
        ``{cycle, candidates, flux, boutons, invocations, b2c}`` : le B2B
        à la racine, le B2C dans ``b2c`` (sans flux).
    """
    del policy, now_iso
    blocs = {}
    for pipeline in CYCLES:
        etape = premiere_etape(conn, pipeline)
        blocs[pipeline] = {
            'cycle': _dernier_cycle(conn, pipeline),
            'candidates': _candidates(conn, pipeline),
            'boutons': boutons_de_etape(conn, etape),
            'invocations': [
                {'id': j['id'], 'titre': j['titre']}
                for j in lister_invocations(conn, etape)
            ],
        }
    return {**blocs['b2b'], 'flux': _flux(conn), 'b2c': blocs['b2c']}
