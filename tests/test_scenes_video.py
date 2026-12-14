#!/usr/bin/env python3
"""Les scènes préfaites des vidéos (décision Q144).

Docker est un faux (``tests/fake_docker.py``) ; la base, les capacités, le
projecteur de Mission Control et l'assembleur sont réels.

Scénarios :
- chaque scène de l'atelier suit le contrat (une fiche complète, le mot
  SCENE pour ses identifiants et son timeline) ;
- « assembler » empile des scènes d'après montage.json : chaque instance a
  ses identifiants, ses variables et ses temps forts relatifs à elle, les
  mots-clés et les sons sont calés sur leur mot ; une scène inconnue ou
  une variable requise absente est refusée ;
- une scène sur mesure d'une vidéo relue « bon » rejoint la bibliothèque,
  et l'atelier vidéo la reçoit ; une scène hors contrat est refusée ;
- un nom déjà pris prend un numéro, la même vidéo remplace la sienne ;
- retirée dans Mission Control, une scène quitte la bibliothèque et
  l'atelier.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from serge.coupe_circuit import set_heartbeat  # noqa: E402
from serge.db.store import default_canon_path, open_db  # noqa: E402
from serge.interpreter.tools import run_capability  # noqa: E402
from serge.mc.proj_systeme import project_scenes_video  # noqa: E402
from serge.paths import files_root  # noqa: E402
from serge.sandbox import bibliotheque, scenes  # noqa: E402
from tests.boutons_d_essai import poser  # noqa: E402
from tests.mc_server_case import McServerCase  # noqa: E402
from tests.test_chantier import faux_docker  # noqa: E402

ATELIER = ROOT / 'serge/sandbox/image_video'
ASSEMBLER = ATELIER / 'bin/assembler'
VIDEO = {'venture_id': 'essai', 'deliverable': 'videos', 'profile': 'video'}
SCENE = """<template>
  <div id="root" data-composition-id="SCENE" data-width="1080"
       data-height="1920">
    <div id="SCENE-titre"></div>
    <img id="SCENE-motif" src="assets/scenes/{nom}/motif.svg" alt="">
  </div>
  <script>
    const v = window.__hyperframes.getVariables();
    document.querySelector('#SCENE-titre').textContent = v.titre;
    const tl = gsap.timeline({{ paused: true }});
    tl.from('#SCENE-titre', {{ scale: 0.5, duration: 0.2 }}, v.temps[0]);
    window.__timelines["SCENE"] = tl;
  </script>
</template>
"""


def fiche(nom: str, titre: str = 'Un titre qui claque') -> str:
    return json.dumps(
        {
            'nom': nom,
            'titre': titre,
            'quand': 'Quand la voix dit le titre.',
            'temps': ['le titre arrive'],
            'variables': [
                {
                    'id': 'titre',
                    'type': 'texte',
                    'label': 'Le titre',
                    'exemple': 'Bonjour',
                    'requis': True,
                    'max': 30,
                }
            ],
            'duree_min': 1,
            'duree_max': 12,
            'place_mots_cles': 'haut',
        },
        ensure_ascii=False,
    )


class ContratDesScenesTests(unittest.TestCase):
    def test_chaque_scene_de_l_atelier_suit_le_contrat(self) -> None:
        dossiers = sorted(
            p for p in (ATELIER / 'scenes').iterdir() if p.is_dir()
        )
        self.assertGreaterEqual(len(dossiers), 10)
        for dossier in dossiers:
            with self.subTest(scene=dossier.name):
                self.assertEqual(scenes._raison(dossier), '')
                f = json.loads((dossier / 'fiche.json').read_text('utf-8'))
                self.assertEqual(f['nom'], dossier.name)
                self.assertTrue(f.get('quand'))
                self.assertIn(
                    f.get('place_mots_cles'), {'haut', 'bas', 'aucune'}
                )
                self.assertLessEqual(f['duree_min'], f['duree_max'])
                for var in f['variables']:
                    self.assertIn('exemple', var, var['id'])
                html = (dossier / 'scene.html').read_text('utf-8')
                self.assertIn('data-composition-id="SCENE"', html)
                for interdit in ('Math.random', 'Date.now', 'repeat: -1'):
                    self.assertNotIn(interdit, html)


class AssemblerTests(unittest.TestCase):
    def setUp(self) -> None:
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        racine = Path(dossier.name)
        self.projet = racine / 'vid_1'
        (self.projet / 'assets').mkdir(parents=True)
        mots = [
            {'i': i, 'mot': f'mot{i}', 'debut': i * 0.5, 'fin': i * 0.5 + 0.4}
            for i in range(12)
        ]
        (self.projet / 'assets/mots.json').write_text(json.dumps(mots))
        (self.projet / 'assets/voix.wav').write_bytes(b'RIFF')
        biblio = racine / 'bibliotheque/titre-essai'
        biblio.mkdir(parents=True)
        (biblio / 'scene.html').write_text(SCENE.format(nom='titre-essai'))
        (biblio / 'fiche.json').write_text(fiche('titre-essai'))
        (biblio / 'motif.svg').write_text('<svg/>')
        atelier = racine / 'atelier'
        (atelier / 'sons').mkdir(parents=True)
        (atelier / 'sons/clic.ogg').write_bytes(b'OggS')
        self.env = {
            **os.environ,
            'ATELIER': str(atelier),
            'ATELIER_SCENES': f'scenes:{biblio.parent}',
        }

    def _assembler(self, montage: dict[str, Any], *args: str) -> dict:
        (self.projet / 'montage.json').write_text(
            json.dumps(montage, ensure_ascii=False)
        )
        fait = subprocess.run(
            [sys.executable, str(ASSEMBLER), *args],
            cwd=self.projet,
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        return json.loads(fait.stdout)

    def test_les_scenes_s_empilent_calees_sur_la_voix(self) -> None:
        resultat = self._assembler(
            {
                'palette': {'fond': '#FFD60A', 'encre': '#111111'},
                'scenes': [
                    {
                        'scene': 'titre-essai',
                        'temps': [1],
                        'variables': {'titre': 'Premier'},
                    },
                    {
                        'scene': 'titre-essai',
                        'des': 6,
                        'temps': [{'mot': 8, 'decalage': -0.1}],
                        'variables': {'titre': "L'été & co"},
                    },
                ],
                'mots_cles': [{'mot': 3, 'texte': '19 €'}],
                'sons': [{'mot': 8, 'son': 'clic.ogg', 'volume': 0.3}],
                'fin': 2,
            }
        )
        self.assertTrue(resultat['ok'], resultat)
        self.assertEqual(
            [s['id'] for s in resultat['scenes']],
            ['s1-titre-essai', 's2-titre-essai'],
        )
        # La voix sans durée lisible finit 0,3 s après son dernier mot ;
        # la dernière scène va jusqu'à deux secondes après elle.
        self.assertEqual(resultat['scenes'][1]['de'], 3.0)
        self.assertEqual(resultat['duree'], 8.2)
        compo = (self.projet / 'compositions/s2-titre-essai.html').read_text()
        self.assertNotIn('SCENE', compo)
        self.assertIn('window.__timelines["s2-titre-essai"]', compo)
        self.assertIn('#s2-titre-essai-titre', compo)
        index = (self.projet / 'index.html').read_text()
        self.assertIn('--color-ground: #FFD60A;', index)
        # Les temps forts sont relatifs à la scène ; l'apostrophe devient
        # française, l'esperluette ne casse pas l'attribut.
        self.assertIn('"temps": [0.9], "sortie": false', index)
        self.assertIn('L’été &amp; co', index)
        self.assertIn('"sortie": true', index)
        mots_cles = (self.projet / 'compositions/mots-cles.html').read_text()
        self.assertIn('"19 €"', mots_cles)
        self.assertIn('data-start="4.033"', index)  # le son : une image après
        self.assertTrue((self.projet / 'assets/sons/clic.ogg').is_file())
        self.assertTrue(
            (self.projet / 'assets/scenes/titre-essai/motif.svg').is_file()
        )

    def test_ce_qui_est_refuse_ou_signale(self) -> None:
        inconnue = self._assembler({'scenes': [{'scene': 'absente'}]})
        self.assertFalse(inconnue['ok'])
        self.assertIn('absente', inconnue['erreur'])
        sans_titre = self._assembler(
            {'scenes': [{'scene': 'titre-essai', 'temps': [1]}]}
        )
        self.assertFalse(sans_titre['ok'])
        self.assertIn('titre', sans_titre['erreur'])
        avertie = self._assembler(
            {
                'scenes': [
                    {'scene': 'titre-essai', 'variables': {'titre': 'x' * 40}}
                ]
            }
        )
        self.assertTrue(avertie['ok'])
        self.assertEqual(len(avertie['avertissements']), 2)
        liste = self._assembler({}, '--scenes')
        self.assertEqual([s['nom'] for s in liste], ['titre-essai'])


class BibliothequeTests(unittest.TestCase):
    def setUp(self) -> None:
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.dossier = Path(dossier.name)
        env = {
            'SERGE_SYSTEM_ROOT': str(self.dossier),
            **faux_docker(self.dossier),
        }
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        atelier = self.dossier / 'atelier-scenes'
        (atelier / 'prix-barre').mkdir(parents=True)
        (atelier / 'prix-barre/fiche.json').write_text('{}')
        patcher = mock.patch.object(scenes, 'ATELIER', atelier)
        patcher.start()
        self.addCleanup(patcher.stop)
        bibliotheque._COPIES.clear()
        self.conn = open_db(default_canon_path())
        self.addCleanup(self.conn.close)
        poser(self.conn)
        set_heartbeat(self.conn, True)
        self.conn.commit()

    def _outil(self, capacite: str, **args: Any) -> dict[str, Any]:
        return run_capability(self.conn, capacite, '', {**VIDEO, **args}, '')

    def _scene(self, video: str, nom: str, html: str = '') -> None:
        for chemin, texte in (
            ('scene.html', html or SCENE.format(nom=nom)),
            ('fiche.json', fiche(nom)),
            ('motif.svg', '<svg/>'),
        ):
            fait = self._outil(
                'sandbox_text_editor',
                command='create',
                path=f'{video}/scenes/{nom}/{chemin}',
                file_text=texte,
            )
            self.assertTrue(fait['ok'], fait)

    def _garder(self, video: str) -> dict[str, Any]:
        return self._outil(
            'sandbox_keep_scenes', dir=video, video_id=video, task_id=''
        )

    def _dans_l_atelier(self) -> Path:
        volume = 'serge-chantier-essai-videos'
        return self.dossier / 'docker/volumes' / volume / '.scenes-serge'

    def test_une_scene_sur_mesure_rejoint_la_bibliotheque(self) -> None:
        self.assertEqual(
            self._garder('vid_1'),
            {'ok': True, 'gardees': [], 'detail': 'aucune scène sur mesure'},
        )
        self._scene('vid_1', 'carte-trajet')
        self._scene('vid_1', 'Mauvais_Nom')
        self._scene('vid_1', 'sans-timeline', html='<template></template>')
        garde = self._garder('vid_1')
        self.assertEqual(garde['gardees'], ['carte-trajet'])
        self.assertEqual(
            {r['scene'] for r in garde['refusees']},
            {'Mauvais_Nom', 'sans-timeline'},
        )
        rangee = files_root() / 'scenes/carte-trajet'
        self.assertTrue((rangee / 'motif.svg').is_file())
        self.assertEqual(
            [
                tuple(r)
                for r in self.conn.execute(
                    'SELECT video_id, title FROM video_scenes'
                    " WHERE deleted_at=''"
                )
            ],
            [('vid_1', 'Un titre qui claque')],
        )
        vue = project_scenes_video(self.conn, {}, '')
        self.assertEqual(vue['atelier'], 1)
        self.assertEqual(vue['scenes'][0]['id'], 'carte-trajet')
        self.assertEqual(
            vue['scenes'][0]['quand'], 'Quand la voix dit le titre.'
        )
        # L'atelier vidéo la reçoit à sa prochaine commande.
        self._outil('sandbox_command', command='true')
        self.assertTrue(
            (self._dans_l_atelier() / 'carte-trajet/scene.html').is_file()
        )

    def test_un_nom_pris_prend_un_numero(self) -> None:
        self._scene('vid_1', 'carte-trajet')
        self._garder('vid_1')
        # Une autre vidéo : un numéro, et ses images suivent son nom.
        self._scene('vid_2', 'carte-trajet')
        self._scene('vid_2', 'prix-barre')
        garde = self._garder('vid_2')
        self.assertEqual(garde['gardees'], ['carte-trajet-2', 'prix-barre-2'])
        html = (files_root() / 'scenes/carte-trajet-2/scene.html').read_text()
        self.assertIn('assets/scenes/carte-trajet-2/motif.svg', html)
        nom = json.loads(
            (files_root() / 'scenes/carte-trajet-2/fiche.json').read_text()
        )['nom']
        self.assertEqual(nom, 'carte-trajet-2')
        # La même vidéo, à son passage suivant : elle remplace la sienne.
        self.assertEqual(self._garder('vid_1')['gardees'], ['carte-trajet'])
        self.assertEqual(
            self.conn.execute('SELECT COUNT(*) FROM video_scenes').fetchone()[
                0
            ],
            3,
        )

    def test_retiree_elle_quitte_la_bibliotheque_et_l_atelier(self) -> None:
        self._scene('vid_1', 'carte-trajet')
        self._garder('vid_1')
        self._outil('sandbox_command', command='true')
        self.assertEqual(
            scenes.retirer_scene(self.conn, 'carte-trajet', 'x'), ''
        )
        self.assertEqual(
            scenes.retirer_scene(self.conn, 'carte-trajet', 'x'),
            'scène inconnue ou déjà retirée',
        )
        self.assertEqual(project_scenes_video(self.conn, {}, '')['scenes'], [])
        self.assertFalse((files_root() / 'scenes/carte-trajet').exists())
        self.assertEqual(
            len(list((files_root() / 'scenes/.retirees').iterdir())), 1
        )
        self._outil('sandbox_command', command='true')
        self.assertFalse((self._dans_l_atelier() / 'carte-trajet').exists())


class RetirerDansMissionControlTests(McServerCase):
    def test_retirer_une_scene_par_la_page_systeme(self) -> None:
        racine = Path(self.tmp.name)
        patcher = mock.patch.dict(
            os.environ, {'SERGE_SYSTEM_ROOT': str(racine)}
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        dossier = files_root() / 'scenes/carte-trajet'
        dossier.mkdir(parents=True)
        (dossier / 'fiche.json').write_text(fiche('carte-trajet'))
        conn = open_db(self.db_path)
        conn.execute(
            'INSERT INTO video_scenes(id, title, venture_id, video_id,'
            " task_id, path, created_at) VALUES('carte-trajet', 'Un trajet',"
            " 'v1', 'vid_1', '', ?, '2026-12-14T10:00:00Z')",
            (str(dossier),),
        )
        conn.commit()
        conn.close()
        cookie = self._auth_cookie()
        refus, _, _ = self._api_post(
            '/owner/api/scene/retirer', {'scene': 'carte-trajet'}
        )
        self.assertNotEqual(refus, 200, 'sans être connecté')
        statut, _, corps = self._api_post(
            '/owner/api/scene/retirer', {'scene': 'carte-trajet'}, cookie
        )
        self.assertEqual(statut, 200, corps)
        statut, _, corps = self._api_post(
            '/owner/api/scene/retirer', {'scene': 'carte-trajet'}, cookie
        )
        self.assertEqual(statut, 400)
        self.assertIn('déjà retirée', json.loads(corps)['erreur'])
        self.assertFalse(dossier.exists())


if __name__ == '__main__':
    unittest.main()
