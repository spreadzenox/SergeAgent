#!/usr/bin/env python3
"""Voir et modifier les fichiers d'un chantier, comme avec l'éditeur
qu'Anthropic donne à Claude.

Un seul outil, quatre commandes, avec les paramètres de l'éditeur
d'Anthropic (``text_editor_20250728``) : appelé directement, Claude le
reçoit sous ce type, qu'il connaît. Exemples :

- ``view`` d'un fichier : ses lignes numérotées (« 12→  return x ») ; un
  long fichier s'arrête à la taille d'un résultat d'outil, et la note dit
  quelles lignes demander ensuite (``view_range``) ;
- ``view`` d'un dossier : ses fichiers, sur deux niveaux ;
- ``str_replace`` : remplace un passage exact, présent une seule fois, et
  montre les lignes autour ;
- ``create`` : écrit un fichier entier ; ``insert`` : ajoute du texte
  après une ligne (0 : au début).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from serge.policy_store import policy_en_vigueur
from serge.sandbox.chantier import (
    MAX_FILE_BYTES,
    _exec,
    _path,
    ensure_chantier,
)

# Les lignes montrées autour d'un passage modifié.
AUTOUR = 4
# Ce qu'on ne liste pas dans un dossier : les dépendances installées.
CACHES = ('*/.*', '*/node_modules*', '*/__pycache__*', '*/.venv*')


def sandbox_text_editor(
    conn: sqlite3.Connection,
    _tool: str,
    args: dict[str, Any],
    _invocation_id: str,
) -> dict[str, Any]:
    """Voir un fichier ou un dossier du chantier, en créer, en modifier."""
    command = str(args.get('command') or '').strip()
    _chantier, name, _profile = ensure_chantier(conn, args)
    try:
        path = _path(args.get('path'))
    except ValueError as exc:
        return {'ok': False, 'code': 'chemin_vide', 'detail': str(exc)}
    if command != 'view' and str(args.get('lecture_seule') or '') == 'oui':
        return {
            'ok': False,
            'code': 'lecture_seule',
            'detail': 'cet outil ne fait que voir les fichiers (view)',
        }
    if command == 'view':
        taille = int(
            policy_en_vigueur(conn)['llm_calls']['tool_result_max_chars']
        )
        return _view(name, path, args.get('view_range'), int(taille * 0.9))
    if command == 'create':
        return _create(name, path, str(args.get('file_text') or ''))
    if command == 'str_replace':
        return _replace(
            name, path, str(args.get('old_str') or ''), args.get('new_str')
        )
    if command == 'insert':
        return _insert(
            name,
            path,
            args.get('insert_line'),
            str(args.get('insert_text') or ''),
        )
    return {
        'ok': False,
        'code': 'commande_inconnue',
        'detail': 'view, create, str_replace ou insert',
    }


def _lire(name: str, path: str) -> tuple[bool, str]:
    done = _exec(
        name, ['head', '-c', str(MAX_FILE_BYTES), '--', path], timeout=60
    )
    if done.returncode != 0:
        return False, (done.stderr or done.stdout or '').strip()[:300]
    return True, done.stdout or ''


def _ecrire(name: str, path: str, content: str) -> tuple[bool, str]:
    done = _exec(
        name,
        ['sh', '-c', 'mkdir -p "$(dirname "$1")" && cat > "$1"', '_', path],
        timeout=60,
        stdin=content,
    )
    if done.returncode != 0:
        return False, (done.stderr or done.stdout or '').strip()[:300]
    return True, ''


def _numeros(lignes: list[str], premiere: int) -> str:
    return '\n'.join(
        f'{numero:6}→{ligne}' for numero, ligne in enumerate(lignes, premiere)
    )


def _view(name: str, path: str, plage: Any, taille: int) -> dict[str, Any]:
    if _exec(name, ['test', '-d', path], timeout=30).returncode == 0:
        exclus = [a for motif in CACHES for a in ('-not', '-path', motif)]
        done = _exec(
            name,
            ['find', path, '-maxdepth', '2', *exclus],
            timeout=60,
        )
        return {
            'ok': done.returncode == 0,
            'path': path,
            'content': '\n'.join(sorted(done.stdout.splitlines())),
        }
    ok, texte = _lire(name, path)
    if not ok:
        return {'ok': False, 'code': 'fichier_illisible', 'detail': texte}
    lignes = texte.splitlines()
    debut, fin = 1, len(lignes)
    if isinstance(plage, list | tuple) and plage:
        try:
            debut = max(1, int(plage[0]))
            if len(plage) > 1 and int(plage[1]) != -1:
                fin = min(fin, int(plage[1]))
        except (TypeError, ValueError):
            return {
                'ok': False,
                'code': 'plage_illisible',
                'detail': 'view_range : [première ligne, dernière ligne]',
            }
    montrees: list[str] = []
    poids = 0
    for ligne in lignes[debut - 1 : fin]:
        poids += len(ligne) + 9
        if montrees and poids > taille:
            break
        montrees.append(ligne)
    derniere = debut + len(montrees) - 1
    result: dict[str, Any] = {
        'ok': True,
        'path': path,
        'lignes': f'{debut} à {derniere} sur {len(lignes)}',
        'content': _numeros(montrees, debut),
    }
    if derniere < fin:
        result['suite'] = (
            f'lignes {derniere + 1} à {fin} pas montrées :'
            f' view_range [{derniere + 1}, {fin}]'
        )
    return result


def _create(name: str, path: str, content: str) -> dict[str, Any]:
    ok, detail = _ecrire(name, path, content)
    if not ok:
        return {'ok': False, 'code': 'ecriture_impossible', 'detail': detail}
    return {'ok': True, 'path': path, 'lignes': len(content.splitlines())}


def _replace(name: str, path: str, old: str, new: Any) -> dict[str, Any]:
    if not old:
        return {'ok': False, 'code': 'passage_vide'}
    ok, texte = _lire(name, path)
    if not ok:
        return {'ok': False, 'code': 'fichier_illisible', 'detail': texte}
    trouves = texte.count(old)
    if trouves != 1:
        lignes = [
            str(texte[:i].count('\n') + 1)
            for i in range(len(texte))
            if texte.startswith(old, i)
        ][:10]
        return {
            'ok': False,
            'code': 'passage_introuvable'
            if not trouves
            else 'passage_multiple',
            'detail': f'le passage apparaît {trouves} fois dans {path}'
            + (
                f' (lignes {", ".join(lignes)}) : ajoute du contexte'
                if lignes
                else ''
            ),
        }
    nouveau = str(new or '')
    ok, detail = _ecrire(name, path, texte.replace(old, nouveau, 1))
    if not ok:
        return {'ok': False, 'code': 'ecriture_impossible', 'detail': detail}
    ligne = texte[: texte.index(old)].count('\n') + 1
    return _extrait(texte.replace(old, nouveau, 1), path, ligne, nouveau)


def _insert(name: str, path: str, apres: Any, ajout: str) -> dict[str, Any]:
    ok, texte = _lire(name, path)
    if not ok:
        return {'ok': False, 'code': 'fichier_illisible', 'detail': texte}
    lignes = texte.splitlines(keepends=True)
    try:
        numero = int(apres)
    except (TypeError, ValueError):
        numero = -1
    if not 0 <= numero <= len(lignes):
        return {
            'ok': False,
            'code': 'ligne_hors_du_fichier',
            'detail': f'insert_line entre 0 et {len(lignes)}',
        }
    if numero and not lignes[numero - 1].endswith('\n'):
        lignes[numero - 1] += '\n'
    ajout = ajout if ajout.endswith('\n') else ajout + '\n'
    resultat = ''.join([*lignes[:numero], ajout, *lignes[numero:]])
    ok, detail = _ecrire(name, path, resultat)
    if not ok:
        return {'ok': False, 'code': 'ecriture_impossible', 'detail': detail}
    return _extrait(resultat, path, numero + 1, ajout)


def _extrait(texte: str, path: str, ligne: int, ecrit: str) -> dict[str, Any]:
    """Les lignes autour de ce qui vient d'être écrit, numérotées : le
    modèle voit le résultat sans relire le fichier."""
    lignes = texte.splitlines()
    debut = max(1, ligne - AUTOUR)
    fin = min(len(lignes), ligne + ecrit.count('\n') + AUTOUR)
    return {
        'ok': True,
        'path': path,
        'content': _numeros(lignes[debut - 1 : fin], debut),
    }
