#!/usr/bin/env python3
"""La règle : le code n'est qu'un interpréteur de la base.

Les noms du pipeline n'apparaissent que dans les fichiers qui remplissent
une nouvelle instance (``config/``). Ce test échoue si l'un de ces noms
apparaît dans le code (``serge/``, ``scripts/``, ``kit/``, ``bin/``) : il
manque alors une capacité générale ou un réglage en base. Les migrations
(``serge/db/v0*.py``), figées, ``pas_encore_branche/`` et ``tests/`` ne
sont pas regardés.

Quatre sortes de noms (décision Q131 pour les trois dernières) :

- une invocation : jamais ;
- une étape : jamais, sauf les exceptions ci-dessous ;
- un outil : jamais, sauf celui qui porte le nom de sa capacité
  (``web_search``), et les exceptions ci-dessous ;
- un type de ticket : seulement ceux qu'ouvre une capacité du code
  (« Appeler un humain » ouvre ``GUICHET``) ; jamais un type du pipeline
  (``PLAN_POC``, ``VIDEO``…), sauf les exceptions ci-dessous.

Une exception qui ne sert plus fait échouer le test : on la retire.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from serge.policy import read_yaml_file  # noqa: E402

DOSSIERS = ('serge', 'scripts', 'kit', 'bin')
SUFFIXES = {'.py', '.js', '.html', '.in', '.sh', ''}

# Les types de tickets qu'ouvre une capacité du code : elle les nomme.
TYPES_DES_CAPACITES = {
    'GUICHET',  # « Appeler un humain », second temps (serge/aide_humaine.py)
    'GUICHET_PRET',  # « Appeler un humain », premier temps
    'FYI',  # « Prévenir les humains » (serge/tickets/inform.py)
    'REQUESTED',  # « Demander une nouvelle capacité »
    'SERVICE',  # « Brancher un service gratuit » (serge/product_services.py)
    'PASSAGE',  # le passage d'une construction (serge/tickets/passage.py)
    'CONNEXION_COMPTE',  # la connexion à un compte web (serge/login_hosts.py)
    'TACHE_ECHOUEE',  # une tâche en échec (serge/interpreter/echec.py)
}

# Les noms que le code a le droit de dire, fichier par fichier, et pourquoi.
EXCEPTIONS: dict[str, dict[str, set[str]]] = {
    'étape': {
        # « caisse » est aussi le mot courant (la fiche Caisse, l'encaissement).
        'serge/mc/libelles.py': {'caisse'},
        'serge/mc/proj_faits.py': {'caisse'},
        'serge/mc/sqlite_catalogue.py': {'caisse'},
        # Des données de démonstration, posées dans des étapes du B2B.
        'scripts/mc-demo.py': {
            'pre_prospection',
            'prospection_light',
            'prospection_lourde',
        },
    },
    'outil': {
        # La boîte d'essai lit les e-mails reçus par les points d'entrée de
        # Resend décrits en base.
        'serge/sandbox/courriel.py': {
            'resend_creer_cle',
            'resend_recu',
            'resend_recus',
        },
        # L'outil « Demander une nouvelle capacité » porte le nom de son
        # module (serge/demande_capacite.py).
        'serge/capabilities/base.py': {'demande_capacite'},
        'serge/interpreter/halt.py': {'demande_capacite'},
        'serge/interpreter/tools.py': {'demande_capacite'},
    },
    'type de ticket': {
        # Des données de démonstration.
        'scripts/mc-demo.py': {'PLAN_POC', 'TEST_POC'},
    },
}


def _noms() -> dict[str, list[str]]:
    pipeline = read_yaml_file(ROOT / 'config/pipeline.yaml')
    tickets = read_yaml_file(ROOT / 'config/ticket-types.yaml')
    outils = pipeline.get('tools') or []
    return {
        'invocation': [
            str(i['id']) for i in pipeline.get('invocations') or []
        ],
        'étape': [str(s['id']) for s in pipeline.get('steps') or []],
        # Un outil qui porte le nom de sa capacité est nommé par elle.
        'outil': [
            str(t['id']) for t in outils if t['id'] != t.get('capability')
        ],
        'type de ticket': [
            str(t)
            for t in (tickets.get('types') or {})
            if t not in TYPES_DES_CAPACITES
        ],
    }


def _trouves(noms: list[str]) -> dict[str, set[str]]:
    """Les noms trouvés dans le code, par fichier."""
    motif = re.compile(r'\b(' + '|'.join(map(re.escape, noms)) + r')\b')
    trouves: dict[str, set[str]] = {}
    for dossier in DOSSIERS:
        for path in sorted((ROOT / dossier).rglob('*')):
            if not path.is_file() or path.suffix not in SUFFIXES:
                continue
            relatif = str(path.relative_to(ROOT))
            if re.fullmatch(r'serge/db/v0\d+\.py', relatif):
                continue
            texte = path.read_text(encoding='utf-8', errors='ignore')
            for trouve in motif.finditer(texte):
                trouves.setdefault(relatif, set()).add(trouve.group(1))
    return trouves


class RegleTests(unittest.TestCase):
    def test_aucun_nom_du_pipeline_dans_le_code(self) -> None:
        for sorte, noms in _noms().items():
            with self.subTest(sorte=sorte):
                self.assertTrue(noms)
                permis = EXCEPTIONS.get(sorte, {})
                en_trop = {
                    fichier: sorted(trouves - permis.get(fichier, set()))
                    for fichier, trouves in _trouves(noms).items()
                    if trouves - permis.get(fichier, set())
                }
                self.assertEqual(
                    en_trop, {}, f'code propre à un(e) {sorte} du pipeline'
                )

    def test_chaque_exception_sert_encore(self) -> None:
        noms = _noms()
        for sorte, fichiers in EXCEPTIONS.items():
            trouves = _trouves(noms[sorte])
            for fichier, permis in fichiers.items():
                with self.subTest(sorte=sorte, fichier=fichier):
                    self.assertEqual(
                        permis - trouves.get(fichier, set()),
                        set(),
                        'exception qui ne sert plus : la retirer',
                    )


if __name__ == '__main__':
    unittest.main()
