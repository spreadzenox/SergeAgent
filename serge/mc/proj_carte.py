#!/usr/bin/env python3
"""Mission Control : la carte du pipeline (page Carte).

Tout ce que la base dit du pipeline, à plat : chaque invocation, ce qui la
lance (un bouton, une horloge, une ligne écrite dans une table), les
tables qu'elle lit et celles où elle écrit, ses outils, les liens vers les
invocations suivantes et les missions qu'elle confie. Rien n'est écrit
ici à la main : une invocation, un lien ou un outil ajouté en base
apparaît sur la carte au passage suivant du flux.

Un onglet par pipeline (le B2B, le B2C : table ``pipelines``), puis celui
des essais, découpés par ce que disent les liens et les déclencheurs :

- **un pipeline** : les invocations de ses étapes, et tout ce que leurs
  liens atteignent (hors couloir d'essai), sans entrer dans les étapes
  d'un autre pipeline (l'atelier vidéo, commun, mène au test d'une idée
  B2C : la carte du B2B s'arrête à l'atelier). Le premier pipeline prend aussi
  les invocations hors étape qu'une horloge ou une écriture lance, et
  celles que rien ne lance (le code les appelle). Une invocation qui ne
  sert qu'en mission y est aussi, au bout de son trait. Une invocation
  hors étape que deux pipelines atteignent est sur les deux cartes ;
- **les essais et les boutons** : les petites chaînes qu'un bouton lance
  à part (l'essai total, les essais des réseaux, les comptes web), et les
  liens du couloir d'essai. Une invocation d'un pipeline qu'elles
  rejoignent y est montrée en fantôme.

Ce qu'une invocation écrit vient de ses règles d'écriture
(``invocation_writes``) ; ce que le code d'une capacité écrit de lui-même
(« Envoyer un message » note l'envoi parti) n'est pas décrit en base, donc
pas sur la carte.

``project_carte`` rend la carte ; ``project_carte_etat`` la dernière
exécution de chaque invocation, qui change bien plus souvent.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from typing import Any

from serge.mc.carte_lecture import (
    declencheurs,
    ecritures,
    invocations,
    lire_liens,
    outils,
    titres_des_tables,
)
from serge.mc.carte_plan import poser

HORS_ETAPE = 'hors_etape'


def _du_pipeline(
    noeuds: Mapping[str, dict[str, Any]],
    liens: list[dict[str, Any]],
    etapes: set[str],
    premier: bool,
) -> set[str]:
    """Les invocations d'un pipeline : celles de ses étapes et, pour le
    premier, celles hors étape qu'une horloge ou une écriture lance ou que
    rien en base ne lance (le code les appelle) ; puis tout ce que leurs
    liens atteignent hors du couloir d'essai, sauf les étapes des autres
    pipelines."""
    toutes_etapes = {case['etape'] for case in noeuds.values()} - {''}
    d_ailleurs = toutes_etapes - etapes
    arrivees = {lien['vers'] for lien in liens}
    en_mission = {
        outil['mission']
        for case in noeuds.values()
        for outil in case['outils']
        if outil['mission']
    }

    def hors_etape_du_premier(ident: str, case: dict[str, Any]) -> bool:
        if not premier or case['etape'] in toutes_etapes:
            return False
        return any(
            d['sorte'] != 'bouton' and d['couloir'] != 'trial'
            for d in case['lance']
        ) or (not case['lance'] and ident not in arrivees | en_mission)

    racines = [
        ident
        for ident, case in noeuds.items()
        if case['etape'] in etapes or hors_etape_du_premier(ident, case)
    ]
    dedans = set(racines)
    a_voir = list(racines)
    while a_voir:
        courant = a_voir.pop()
        for lien in liens:
            if (
                lien['de'] == courant
                and lien['couloir'] != 'trial'
                and lien['vers'] not in dedans
                and noeuds[lien['vers']]['etape'] not in d_ailleurs
            ):
                dedans.add(lien['vers'])
                a_voir.append(lien['vers'])
    return dedans


def _essais(
    noeuds: Mapping[str, dict[str, Any]],
    liens: list[dict[str, Any]],
    principal: set[str],
) -> tuple[list[str], list[dict[str, Any]]]:
    """Les cases et les liens de l'onglet des essais : ce qu'un bouton
    lance à part, et les liens du couloir d'essai. La chaîne s'arrête où
    elle rejoint un pipeline (``principal`` : les invocations de tous les
    pipelines)."""
    dedans = [
        ident
        for ident, case in noeuds.items()
        if ident not in principal
        and any(d['sorte'] == 'bouton' for d in case['lance'])
    ]
    vus = set(dedans)
    gardes = []
    a_voir = list(dedans)

    def ajoute(ident: str, suite: bool) -> None:
        if ident not in vus:
            vus.add(ident)
            dedans.append(ident)
            if suite:
                a_voir.append(ident)

    for lien in liens:
        if lien['couloir'] == 'trial':
            gardes.append(lien)
            ajoute(lien['de'], lien['de'] not in principal)
            ajoute(lien['vers'], lien['vers'] not in principal)
    while a_voir:
        courant = a_voir.pop()
        for lien in liens:
            if lien['de'] == courant and lien not in gardes:
                gardes.append(lien)
                ajoute(lien['vers'], lien['vers'] not in principal)
    return dedans, gardes


def _chaines(ids: list[str], liens: list[dict[str, Any]]) -> list[list[str]]:
    """Les cases rangées par chaîne : deux cases reliées sont de la même."""
    chef = {i: i for i in ids}

    def racine(ident: str) -> str:
        while chef[ident] != ident:
            chef[ident] = chef[chef[ident]]
            ident = chef[ident]
        return ident

    for lien in liens:
        if lien['de'] in chef and lien['vers'] in chef:
            chef[racine(lien['de'])] = racine(lien['vers'])
    chaines: dict[str, list[str]] = {}
    for ident in ids:
        chaines.setdefault(racine(ident), []).append(ident)
    return list(chaines.values())


def _onglet(
    bandes: list[dict[str, Any]],
    cases: dict[str, dict[str, Any]],
    liens: list[dict[str, Any]],
) -> dict[str, Any]:
    plan = poser(bandes, cases, [(lien['de'], lien['vers']) for lien in liens])
    return {**plan, 'noeuds': list(cases.values()), 'liens': liens}


def _onglet_pipeline(
    conn: sqlite3.Connection,
    pipeline: str,
    noeuds: Mapping[str, dict[str, Any]],
    liens: list[dict[str, Any]],
    missions: list[dict[str, Any]],
    dedans: set[str],
) -> dict[str, Any]:
    """La carte d'un pipeline : une bande par étape, dans l'ordre de sa
    chaîne, puis « Hors étape »."""
    # Ce qui ne sert au pipeline qu'en mission, au bout de son trait.
    en_mission = {m['vers'] for m in missions if m['de'] in dedans} - dedans
    etapes = [
        (str(r[0]), str(r[1] or r[0]))
        for r in conn.execute(
            'SELECT id, titre FROM pipeline_steps WHERE pipeline_id=?'
            ' ORDER BY rang, id',
            (pipeline,),
        )
    ]
    # L'ordre de la base dans chaque bande : celui des lignes.
    ordre = {ident: n for n, ident in enumerate(noeuds)}
    bandes: list[dict[str, Any]] = [
        {
            'id': etape,
            'titre': f'{numero}. {titre}',
            'noeuds': sorted(
                (i for i in dedans if noeuds[i]['etape'] == etape),
                key=ordre.__getitem__,
            ),
        }
        for numero, (etape, titre) in enumerate(etapes, 1)
    ]
    connues = {etape for etape, _ in etapes}
    bandes.append(
        {
            'id': HORS_ETAPE,
            'titre': 'Hors étape',
            'sous_titre': 'Les conversations, et ce qui sert à plusieurs'
            ' étapes.',
            'noeuds': [
                i
                for i in noeuds
                if (i in dedans and noeuds[i]['etape'] not in connues)
                or i in en_mission
            ],
        }
    )
    tout = dedans | en_mission
    liens_du_pipeline = [
        lien
        for lien in [*liens, *missions]
        if lien.get('couloir') != 'trial'
        and lien['de'] in tout
        and lien['vers'] in tout
        and (lien['sorte'] == 'mission' or lien['de'] in dedans)
    ]
    cases = {
        i: {**noeuds[i], 'mission_seule': i in en_mission}
        for i in noeuds
        if i in tout
    }
    return _onglet(bandes, cases, liens_du_pipeline)


def _onglet_essais(
    noeuds: Mapping[str, dict[str, Any]],
    liens: list[dict[str, Any]],
    pipelines: set[str],
) -> dict[str, Any]:
    """Les essais et les boutons : une bande par petite chaîne lancée par
    un bouton, puis le couloir d'essai."""
    essais, liens_essais = _essais(noeuds, liens, pipelines)
    ordre = {ident: n for n, ident in enumerate(noeuds)}
    # Une case d'un pipeline qu'un essai rejoint : en fantôme, sans ses
    # rangées (elles sont dans l'onglet de son pipeline).
    cases_essais = {
        i: {**noeuds[i], 'fantome': True, 'lance': [], 'lit': [], 'ecrit': []}
        if i in pipelines
        else {**noeuds[i], 'fantome': False}
        for i in sorted(essais, key=ordre.__getitem__)
    }
    bandes_essais = []
    couloir: list[str] = []
    for chaine in _chaines(list(cases_essais), liens_essais):
        boutons = [
            d['titre']
            for i in chaine
            if i not in pipelines
            for d in noeuds[i]['lance']
            if d['sorte'] == 'bouton'
        ]
        if not boutons:
            couloir += chaine
            continue
        bandes_essais.append(
            {
                'id': f'essai:{chaine[0]}',
                'titre': ' · '.join(dict.fromkeys(boutons)),
                'sous_titre': 'Une chaîne lancée par un bouton.',
                'noeuds': chaine,
            }
        )
    if couloir:
        bandes_essais.append(
            {
                'id': 'couloir',
                'titre': 'Couloir d’essai',
                'sous_titre': 'Les liens qui ne jouent que pendant un'
                ' essai total, entre des invocations d’un pipeline.',
                'noeuds': couloir,
            }
        )
    return _onglet(bandes_essais, cases_essais, liens_essais)


def project_carte(
    conn: sqlite3.Connection, policy: Mapping[str, Any], now: str
) -> dict[str, Any]:
    """La carte : un onglet par pipeline, puis celui des essais.

    Returns:
        ``{onglets: [{id, titre}]}``, et chaque onglet sous son id :
        ``{bandes, noeuds, liens, largeur, hauteur}``. Exemple : ``onglets`` vaut ``[{id: 'b2b',
        titre: 'Pipeline B2B'}, {id: 'b2c', …}, {id: 'essais', …}]``. Une
        case : son id, son titre, sa sorte, ce qui la lance, ce qu'elle
        lit, ce qu'elle écrit, ses outils, et sa place (``x, y, w, h,
        carte_y``). Un lien : ``de``, ``vers``, sa sorte (``lien`` ou
        ``mission``), sa condition, son couloir.
    """
    _ = (policy, now)
    tables = titres_des_tables(conn)
    noeuds = invocations(conn)
    declencheurs(conn, noeuds)
    missions = outils(conn, noeuds, tables)
    ecritures(conn, noeuds, tables)
    liens = lire_liens(conn, noeuds)
    carte: dict[str, Any] = {'onglets': []}
    dans_un_pipeline: set[str] = set()
    for rang, (ident, titre) in enumerate(
        conn.execute('SELECT id, title FROM pipelines ORDER BY rang, id')
    ):
        etapes = {
            str(r[0])
            for r in conn.execute(
                'SELECT id FROM pipeline_steps WHERE pipeline_id=?', (ident,)
            )
        }
        dedans = _du_pipeline(noeuds, liens, etapes, premier=rang == 0)
        dans_un_pipeline |= dedans
        carte['onglets'].append(
            {'id': str(ident), 'titre': f'Pipeline {titre or ident}'}
        )
        carte[str(ident)] = _onglet_pipeline(
            conn, str(ident), noeuds, liens, missions, dedans
        )
    carte['onglets'].append({'id': 'essais', 'titre': 'Essais et boutons'})
    carte['essais'] = _onglet_essais(noeuds, liens, dans_un_pipeline)
    return carte


def project_carte_etat(
    conn: sqlite3.Connection, policy: Mapping[str, Any], now: str
) -> dict[str, Any]:
    """La dernière exécution de chaque invocation : la dernière tâche
    partie (en cours, finie, en échec…), avec son heure et son erreur.

    Returns:
        ``{invocations: {id: {tache, statut, commencee, finie, erreur}}}``.
    """
    _ = (policy, now)
    return {
        'invocations': {
            str(r[0]): {
                'tache': str(r[1]),
                'statut': str(r[2]),
                'commencee': str(r[3] or ''),
                'finie': str(r[4] or ''),
                'erreur': str(r[5] or ''),
            }
            for r in conn.execute(
                'SELECT t.invocation_id, t.id, t.status, t.started_at,'
                ' t.finished_at, t.last_error FROM tasks t JOIN ('
                "SELECT MAX(rowid) AS r FROM tasks WHERE status<>'ready'"
                ' GROUP BY invocation_id) d ON d.r=t.rowid'
            )
        }
    }
