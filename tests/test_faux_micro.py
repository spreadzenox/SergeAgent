#!/usr/bin/env python3
"""« Brancher un faux micro » (décision Q137), avec un faux navigateur.

Le relecteur de Piano Une Fois ne pouvait pas jouer une partie : le
navigateur sans écran n'a pas de micro. L'outil fait passer la session au
vrai Chrome, y pose le fichier WAV voulu à la place du micro, et accorde
ou refuse le micro au site de la page. Scénarios : un son du site (lu par
la page), le silence avec le micro refusé, un fichier qui n'est pas un
WAV, une page pas encore ouverte, un son d'un autre site. Et le silence de
départ du vrai Chrome (``image_chrome/demarrer.sh``) est un WAV lisible.
"""

from __future__ import annotations

import base64
import io
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from serge.sandbox import micro  # noqa: E402


def _wav(octets_audio: bytes = b'\1\0' * 800) -> bytes:
    tampon = io.BytesIO()
    with wave.open(tampon, 'wb') as sortie:
        sortie.setnchannels(1)
        sortie.setsampwidth(2)
        sortie.setframerate(8000)
        sortie.writeframes(octets_audio)
    return tampon.getvalue()


class FauxContexte:
    def __init__(self) -> None:
        self.permissions: list[tuple] = []

    def grant_permissions(self, quoi: list[str], origin: str) -> None:
        self.permissions.append(('accorder', tuple(quoi), origin))

    def clear_permissions(self) -> None:
        self.permissions.append(('retirer',))


class FaussePage:
    def __init__(self, url: str, fichiers: dict[str, bytes]) -> None:
        self.url = url
        self.fichiers = fichiers
        self.lus: list[str] = []

    def evaluate(self, _script: str, arguments: list) -> dict:
        url = arguments[0]
        self.lus.append(url)
        if url not in self.fichiers:
            return {'erreur': 'le fichier répond 404'}
        return {'b64': base64.b64encode(self.fichiers[url]).decode()}


class FauxMicroTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        self.passees: set[str] = set()
        self.passages: list[str] = []
        self.poses: list[tuple[str, bytes]] = []
        self.contexte = FauxContexte()
        self.page = FaussePage(
            'https://staging-piano.exemple.fr/jouer',
            {'https://staging-piano.exemple.fr/test/notes-piano.wav': _wav()},
        )
        session = mock.Mock(page=self.page, context=self.contexte)

        def passer(_conn, task_id, _account=''):
            self.passages.append(task_id)
            self.passees.add(task_id)
            return ''

        def docker(args, timeout=0):
            self.poses.append((args[2], Path(args[1]).read_bytes()))
            return mock.Mock(stdout='')

        for cible, faux in (
            ('_PASSEES', self.passees),
            ('_passer_au_vrai_chrome', passer),
            ('_session', lambda *_a, **_k: session),
            ('docker', docker),
        ):
            patcher = mock.patch.object(micro, cible, faux)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _brancher(self, **args: str) -> dict:
        return micro.fake_microphone(
            self.conn, 'navigateur_micro', {'task_id': 't1', **args}, 'relire'
        )

    def test_un_son_du_site_est_branche_et_le_micro_accorde(self) -> None:
        rendu = self._brancher(son='/test/notes-piano.wav')
        self.assertTrue(rendu['ok'], rendu)
        self.assertEqual(self.passages, ['t1'])
        self.assertEqual(
            self.page.lus,
            ['https://staging-piano.exemple.fr/test/notes-piano.wav'],
        )
        self.assertEqual(
            self.poses, [('serge-vrai-chrome:/tmp/serge-micro.wav', _wav())]
        )
        self.assertEqual(
            self.contexte.permissions,
            [
                (
                    'accorder',
                    ('microphone',),
                    'https://staging-piano.exemple.fr',
                )
            ],
        )
        self.assertEqual(rendu['secondes'], 0.1)
        # Déjà dans le vrai Chrome, la session n'y repasse pas.
        self._brancher(son='/test/notes-piano.wav')
        self.assertEqual(self.passages, ['t1'])

    def test_le_silence_et_le_micro_refuse(self) -> None:
        rendu = self._brancher(permission='refuser')
        self.assertTrue(rendu['ok'], rendu)
        self.assertEqual(rendu['son'], 'silence')
        with wave.open(io.BytesIO(self.poses[0][1]), 'rb') as son:
            self.assertEqual(
                son.readframes(son.getnframes()).strip(b'\0'), b''
            )
        self.assertEqual(self.contexte.permissions, [('retirer',)])

    def test_un_fichier_qui_n_est_pas_un_wav_est_refuse(self) -> None:
        self.page.fichiers['https://staging-piano.exemple.fr/test/x.wav'] = (
            b'<html>introuvable</html>'
        )
        rendu = self._brancher(son='/test/x.wav')
        self.assertFalse(rendu['ok'])
        self.assertIn('n’est pas un fichier WAV', rendu['detail'])
        self.assertEqual((self.poses, self.contexte.permissions), ([], []))
        rendu = self._brancher(son='/test/absent.wav')
        self.assertEqual(rendu['detail'], 'le fichier répond 404')

    def test_il_faut_d_abord_ouvrir_la_page(self) -> None:
        self.page.url = 'about:blank'
        rendu = self._brancher(son='/test/notes-piano.wav')
        self.assertFalse(rendu['ok'])
        self.assertIn('ouvre d’abord la page du produit', rendu['detail'])

    def test_un_son_d_un_autre_site_passe_par_la_garde_du_web(self) -> None:
        with mock.patch.object(micro, '_du_web', return_value=_wav()) as web:
            rendu = self._brancher(son='https://sons.exemple.org/la.wav')
        self.assertTrue(rendu['ok'], rendu)
        web.assert_called_once_with('https://sons.exemple.org/la.wav')
        self.assertEqual(self.page.lus, [])
        with self.assertRaises(micro.PageError):
            micro._du_web('http://127.0.0.1/la.wav')

    def test_le_silence_de_depart_du_vrai_chrome_est_un_wav(self) -> None:
        script = (
            ROOT / 'serge' / 'sandbox' / 'image_chrome' / 'demarrer.sh'
        ).read_text(encoding='utf-8')
        lignes = [
            ligne
            for ligne in script.splitlines()
            if re.match(r'(printf|head) .*"\$MICRO"$', ligne)
        ]
        self.assertEqual(len(lignes), 2)
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / 'micro.wav'
            subprocess.run(
                ['sh', '-c', '\n'.join(lignes)],
                env={'MICRO': str(chemin), 'PATH': '/usr/bin:/bin'},
                check=True,
            )
            with wave.open(str(chemin), 'rb') as son:
                self.assertEqual(
                    (son.getnchannels(), son.getframerate(), son.getnframes()),
                    (1, 8000, 800),
                )


if __name__ == '__main__':
    unittest.main()
