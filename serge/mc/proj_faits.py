#!/usr/bin/env python3
"""Fiches occurrences : venture, campagne, contact, caisse."""

from __future__ import annotations

import sqlite3
from typing import Any

from serge.funnels.contacts import addresses
from serge.funnels.depense import (
    depense_business,
    points_par_euro,
    texte_euros,
)
from serge.funnels.points import (
    points_contact,
    points_prospects,
    texte_points,
)
from serge.mc.libelles import (
    ETATS_CAMPAGNE,
    ETATS_FACTURE,
    FUNNEL,
    LIFECYCLE,
    REGIMES,
)
from serge.mc.proj_b2c import fiche_b2c, titre_pipeline
from serge.mc.proj_objet_base import _champs, _liens, _row
from serge.mc.proj_produit import boutons_du_business, cadres_produit


def _venture(conn: sqlite3.Connection, ident: str) -> dict | None:
    row = _row(conn, 'SELECT * FROM ventures WHERE id=?', (ident,))
    if row is None:
        return None
    # Une idée du B2C a sa fiche à elle : ni contacts, ni campagnes.
    if row['pipeline_id'] == 'b2c':
        return fiche_b2c(conn, row, boutons_du_business(conn, ident))
    camps = conn.execute(
        'SELECT id, channel, state FROM campaigns WHERE venture_id=?',
        (ident,),
    ).fetchall()
    people = conn.execute(
        'SELECT id, display, funnel_state FROM contacts WHERE venture_id=?',
        (ident,),
    ).fetchall()
    txs = conn.execute(
        'SELECT id, amount_eur, status FROM transactions WHERE venture_id=?',
        (ident,),
    ).fetchall()
    # La grille de points : la meilleure réaction de chaque prospect, et ce
    # que le business a dépensé.
    scores = points_prospects(conn, ident)
    total = sum(v['points'] for v in scores.values())
    depense = depense_business(conn, ident)
    par_euro = points_par_euro(total, depense['total_eur'])
    sans_cout = (
        f' ; {depense["jetons_sans_cout"]} jetons sans coût connu, non comptés'
        if depense['jetons_sans_cout']
        else ''
    )
    preuves = conn.execute(
        'SELECT d.id, d.title FROM venture_sources s'
        ' JOIN listen_docs d ON d.id=s.doc_id WHERE s.venture_id=?'
        ' ORDER BY d.fetched_at',
        (ident,),
    ).fetchall()
    enfants = _liens(
        [
            ('listen_doc', str(d[0]), f'Preuve : {d[1] or d[0]}')
            for d in preuves
        ]
        + [
            (
                'campagne',
                str(c[0]),
                f'{c[1]} · {ETATS_CAMPAGNE.get(c[2], c[2])}',
            )
            for c in camps
        ]
        + [
            (
                'client' if p[2] == 'CUSTOMER' else 'prospect',
                str(p[0]),
                f'{p[1] or p[0]} · {FUNNEL.get(p[2], p[2])}'
                + (
                    f' · {texte_points(scores[p[0]]["points"])} points'
                    if p[0] in scores
                    else ''
                ),
            )
            for p in people
        ]
        + [
            (
                'facture',
                str(t[0]),
                f'{t[1]} € · {ETATS_FACTURE.get(t[2], t[2])}',
            )
            for t in txs
        ]
    )
    # Chaque brouillon de ce business attend-il un humain (Q85) ?
    valide = bool(row['validate_drafts'])
    bascule = {
        'libelle': 'Ne plus valider les brouillons'
        if valide
        else 'Valider chaque brouillon',
        'route': '/owner/api/business/validation',
        'charge': {'venture_id': ident, 'actif': not valide},
        'confirmer': (
            'Les brouillons partiront seuls ; Serge demandera encore quand'
            ' il a un doute.'
            if valide
            else 'Chaque brouillon de ce business ouvrira un ticket, envoyé'
            ' à chaque administrateur, et attendra sa validation.'
        ),
    }
    return {
        'type': 'venture',
        'id': ident,
        'titre': row['name'] or ident,
        'pourquoi': 'Une idée de business, de sa formulation à ses clients.',
        'actions': [bascule, *boutons_du_business(conn, ident)],
        'cadres': [*_test_leger(conn, ident), *cadres_produit(conn, ident)],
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
                (
                    'Serge peut avancer tout seul',
                    'oui' if row['schedulable'] else 'non',
                ),
                (
                    'Chaque brouillon attend un humain',
                    'oui' if valide else 'non (Serge demande s’il a un doute)',
                ),
                (
                    'Points',
                    f'{texte_points(total)}'
                    f' ({len(scores)} prospects ont réagi ; chacun compte'
                    ' pour sa meilleure réaction)',
                ),
                (
                    'Dépensé',
                    f'{texte_euros(depense["total_eur"])} € (modèles'
                    f' {texte_euros(depense["modeles_eur"])} € ;'
                    f' {texte_points(depense["minutes"])} minutes d’appel,'
                    f' {texte_euros(depense["appels_eur"])} €{sans_cout})',
                ),
                (
                    'Points par euro',
                    texte_points(par_euro)
                    if par_euro is not None
                    else 'rien dépensé',
                ),
                ('Ce qu’il vend et à qui', row['description'] or '—'),
                ('Famille', row['family'] or '—'),
                ('Pourquoi il a été choisi', row['choice_reason'] or '—'),
            ]
        ),
        'enfants': enfants,
        'preuve': '',
    }


def _test_leger(conn: sqlite3.Connection, ident: str) -> list[dict]:
    """Le compte rendu du test léger d'un business : ses chiffres, son
    verdict et son bilan. Rien avant la fin du test."""
    row = conn.execute(
        'SELECT figures, verdict, verdict_reason, summary FROM test_reports'
        ' WHERE venture_id=? ORDER BY created_at DESC, rowid DESC LIMIT 1',
        (ident,),
    ).fetchone()
    if row is None:
        return []
    verdict = 'Retenu' if row[1] == 'retenu' else 'Non retenu'
    lignes = [str(row[0]), f'{verdict} : {row[2]}.']
    if row[3]:
        lignes += ['', 'Bilan :', str(row[3])]
    return [{'titre': 'Le test léger', 'pre': '\n'.join(lignes)}]


def _campagne(conn: sqlite3.Connection, ident: str) -> dict | None:
    row = _row(conn, 'SELECT * FROM campaigns WHERE id=?', (ident,))
    if row is None:
        return None
    touches = conn.execute(
        'SELECT id, status, channel FROM touches WHERE campaign_id=?',
        (ident,),
    ).fetchall()
    phase = PHASES.get(row['phase'], row['phase'])
    trouves = conn.execute(
        'SELECT COUNT(DISTINCT contact_id),'
        " COUNT(DISTINCT CASE WHEN status='sent' THEN contact_id END)"
        " FROM touches WHERE campaign_id=? AND kind='first'",
        (ident,),
    ).fetchone()
    return {
        'type': 'campagne',
        'id': ident,
        'titre': f'{phase}, par {row["channel"]}',
        'pourquoi': 'Une campagne : un business, une phase (le test léger ou'
        ' la prospection lourde) et un canal.',
        'champs': _champs(
            [
                ('État', ETATS_CAMPAGNE.get(row['state'], row['state'])),
                ('Prospects visés', row['n_target']),
                ('Par semaine', row['n_week'] or '—'),
                ('Prospects trouvés', trouves[0]),
                ('Prospects contactés', trouves[1]),
                ('Cible', row['target'] or '—'),
                ('Angle', row['angle'] or '—'),
                ('Début', row['started_at'] or '—'),
                ('Fin prévue', row['planned_end_at'] or '—'),
                ('Raison de sa fin', row['end_reason'] or '—'),
                ('Business', row['venture_id']),
            ]
        ),
        'enfants': _liens(
            [('venture', row['venture_id'], 'Venture')]
            + [('touch', str(t[0]), f'{t[2]} · {t[1]}') for t in touches[:20]]
        ),
        'preuve': '',
    }


PHASES = {'smoke': 'Test léger', 'full': 'Prospection lourde'}


CANAUX_ADRESSE = {'email': 'E-mail', 'phone': 'Téléphone'}
CANAUX_REACTION = {'email': 'par e-mail', 'voice': 'au téléphone'}


def _contact(conn: sqlite3.Connection, ident: str) -> dict | None:
    row = _row(conn, 'SELECT * FROM contacts WHERE id=?', (ident,))
    if row is None:
        return None
    typ = 'client' if row['funnel_state'] == 'CUSTOMER' else 'prospect'
    adresses = addresses(conn, ident)
    score = points_contact(conn, ident)
    return {
        'type': typ,
        'id': ident,
        'titre': row['display'] or ident,
        'pourquoi': (
            'Un client a déjà payé. Tout le reste de son histoire reste là.'
            if typ == 'client'
            else 'Quelqu’un de contacté, pas encore payé. On voit où il en est.'
        ),
        'champs': _champs(
            [
                (
                    'Où il en est',
                    FUNNEL.get(row['funnel_state'], row['funnel_state']),
                ),
                (
                    'Comment on s’est parlé',
                    REGIMES.get(row['regime'], row['regime']),
                ),
                (
                    'Points',
                    f'{texte_points(score["points"])} (meilleure réaction :'
                    f' {score["reaction"]}, {CANAUX_REACTION.get(score["canal"], score["canal"])})'
                    if score
                    else 'pas encore de réaction',
                ),
            ]
            + [
                (
                    CANAUX_ADRESSE.get(a['channel'], a['channel']),
                    a['value'] if a['active'] else f'{a["value"]} (coupée)',
                )
                for a in adresses
            ]
            + [
                ('Idée de business', row['venture_id']),
            ]
        ),
        'enfants': _liens([('venture', row['venture_id'], 'Venture')]),
        'preuve': '',
    }


def _facture(conn: sqlite3.Connection, ident: str) -> dict | None:
    row = _row(conn, 'SELECT * FROM transactions WHERE id=?', (ident,))
    if row is None:
        return None
    return {
        'type': 'facture',
        'id': ident,
        'titre': f'{row["amount_eur"]} € · {ETATS_FACTURE.get(row["status"], row["status"])}',
        'pourquoi': 'L’argent qui est vraiment passé, ou qui est en train.',
        'champs': _champs(
            [
                ('Montant', f'{row["amount_eur"]} {row["currency"]}'),
                ('État', ETATS_FACTURE.get(row['status'], row['status'])),
                ('Référence', row['intent_id']),
                ('Idée de business', row['venture_id']),
            ]
        ),
        'enfants': _liens([('venture', row['venture_id'], 'Venture')]),
        'preuve': row['receipt_json'] or '',
    }


def _abo(conn: sqlite3.Connection, ident: str) -> dict | None:
    row = _row(conn, 'SELECT * FROM subscriptions WHERE id=?', (ident,))
    if row is None:
        return None
    return {
        'type': 'abonnement',
        'id': ident,
        'titre': f'{row["amount_eur"]} € / {row["period"]}',
        'pourquoi': 'Un paiement qui revient tout seul (chaque mois, par exemple).',
        'champs': _champs(
            [
                ('État', row['status']),
                ('Via', row['provider']),
                ('Idée de business', row['venture_id']),
            ]
        ),
        'enfants': _liens([('venture', row['venture_id'], 'Venture')]),
        'preuve': '',
    }


def _fiche_compte(conn: sqlite3.Connection, ident: str) -> dict | None:
    from serge.mc.proj_compte import project_compte

    return project_compte(conn, ident)


def _plateforme(conn: sqlite3.Connection, ident: str) -> dict | None:
    comptes = conn.execute(
        'SELECT id, login, status FROM web_accounts WHERE id=?',
        (ident,),
    ).fetchall()
    docs = conn.execute(
        'SELECT id, title FROM listen_docs WHERE source=? LIMIT 12',
        (ident,),
    ).fetchall()
    camps = conn.execute(
        'SELECT id, state FROM campaigns WHERE channel=?', (ident,)
    ).fetchall()
    if not comptes and not docs and not camps:
        return None
    return {
        'type': 'plateforme',
        'id': ident,
        'titre': ident,
        'pourquoi': 'Un endroit du web : compte, essai, ou pages lues (Reddit, e-mail…).',
        'champs': _champs(
            [
                ('Comptes', len(comptes)),
                ('Pages lues', len(docs)),
                ('Essais', len(camps)),
            ]
        ),
        'enfants': _liens(
            [('compte', str(c[0]), str(c[1])) for c in comptes]
            + [('listen_doc', str(d[0]), d[1] or d[0]) for d in docs]
            + [('campagne', str(c[0]), str(c[1])) for c in camps]
        ),
        'preuve': '',
    }


def project_fait_pipe(
    conn: sqlite3.Connection, typ: str, ident: str
) -> dict[str, Any] | None:
    """Venture / campagne / contact / caisse / compte."""
    fn = {
        'venture': _venture,
        'campagne': _campagne,
        'prospect': _contact,
        'client': _contact,
        'facture': _facture,
        'abonnement': _abo,
        'compte': _fiche_compte,
        'plateforme': _plateforme,
    }.get(typ)
    return None if fn is None else fn(conn, ident)
