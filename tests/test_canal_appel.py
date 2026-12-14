#!/usr/bin/env python3
"""Le canal appel de bout en bout (lot 8, PR 3).

Seuls le pont téléphonique (sa réponse à « composer »), le fournisseur de
la voix en direct et le modèle sont des faux. Le pipeline en base,
l'interpréteur, les garde-fous, le journal des appels, l'agent vocal et
la pompe AudioSocket sont réels.

Scénarios :
- un appel part depuis le pipeline, avec son but ; un appel interrompu est
  retrouvé dans le journal, jamais recomposé ;
- hors des heures d'appel, l'appel attend le prochain créneau (Q83) ;
  la file « Appels » coupée, rien n'est composé ;
  le pont qui refuse pour un temps fait attendre aussi ; un refus net fait
  échouer l'envoi ;
- l'agent sait à qui il parle : sa fiche, son fil, le but de l'appel ; il
  note l'e-mail qu'on lui dicte ; un appelant inconnu reconnu par son nom
  est rattaché à sa fiche ;
- la transcription entre dans le fil et lance « Traiter une réponse » ; la
  suite part par e-mail si Serge a l'adresse, sinon Serge rappelle (Q83) ;
- un appel complet par la pompe AudioSocket : l'UUID dit le numéro, les
  outils demandés sont exécutés, la transcription des deux voix est rangée ;
- la fin d'un appel (décision Q133) : la personne raccroche pendant que
  Serge se présente (une désinscription, plus aucun appel), Serge raccroche
  après son message sur un répondeur, ou quand plus personne ne parle ; il
  laisse dire « allô » avant de parler ;
- l'enregistrement d'un appel en voix directe s'écoute depuis la page Voix :
  le plan d'appel (un faux Asterisk l'exécute) lui donne le nom de l'appel,
  le pont le retrouve ; sans fichier, la page ne propose pas d'écoute.
"""

from __future__ import annotations

import base64
import contextlib
import io
import json
import os
import re
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kit.asterisk import render_extensions  # noqa: E402
from serge.channels.adapters import ADAPTERS  # noqa: E402
from serge.channels.base import Adapter, Outgoing  # noqa: E402
from serge.coupe_circuit import set_heartbeat  # noqa: E402
from serge.db.store import default_canon_path, open_db, utcnow  # noqa: E402
from serge.interpreter.queue import process_one  # noqa: E402
from serge.interpreter.tasks import enqueue_task  # noqa: E402
from serge.mc.proj_voice import project_cdr_appels  # noqa: E402
from serge.paths import system_root  # noqa: E402
from serge.policy_store import set_setting  # noqa: E402
from serge.voice.agent import (  # noqa: E402
    close_interrupted_calls,
    finish_call,
    hear,
    instructions,
    peer_from_uuid,
    run_tool_call,
    start_call,
    tools,
)
from serge.voice.audiosocket import encode  # noqa: E402
from serge.voice.ledger import VoiceLedger  # noqa: E402
from serge.voice.policy import default_ledger_path  # noqa: E402
from serge.voice.s2s import pump  # noqa: E402
from tests.test_conversations import FauxModele  # noqa: E402

MARC = '+33612345678'
# 20 ms de « parole » à 8 kHz, comme un fournisseur l'envoie.
VOIX = base64.b64encode(b'\x00\x40\x00\xc0' * 80).decode()
MARDI_MIDI = '2026-09-08T10:30:00+00:00'
DIMANCHE = '2026-09-06T10:30:00+00:00'
SUITE = 'Voici la documentation promise.'
# Serge demande à raccrocher, comme Phonic le transmet au pont.
RACCROCHER = (
    'tool',
    {'call_id': 'o1', 'name': 'raccrocher_appel', 'arguments': '{}'},
)


def _asterisk(direction: str, phone: str) -> tuple[bytes, Path]:
    """Un faux Asterisk : ce que le plan d'appel généré par kit/asterisk.py
    fait d'un appel du 1er décembre 2026 à 14 h 30 min 55 s. Rend l'UUID
    donné à AudioSocket et le fichier où l'appel est enregistré.

    Il ne connaît que les formes que le plan utilise : ``${NOM}``,
    ``${NOM:début:longueur}``, FILTER et STRFTIME.
    """
    root = str(system_root())
    plan = render_extensions(
        {
            'features': {'phone_voice': True},
            'paths': {'home': root, 'system_root': root, 'config_root': root},
            'identity': {'phone_voice_number': '+33162000001'},
            'phone_voice': {'sip_server': 'sip.example.com'},
        },
        {},
    )
    contexte = 'serge-in' if direction == 'inbound' else 'serge-s2s'
    source = '${CALLERID(num)}' if direction == 'inbound' else '${ARG1}'
    fonctions = {
        '${FILTER(0-9+,' + source + ')}': phone,
        '${FILTER(0-9,' + source + ')}': phone.lstrip('+'),
        '${STRFTIME(${EPOCH},,%y%m%d%H%M%S)}': '261201143055',
    }
    variables: dict[str, str] = {}

    def valeur(m: re.Match[str]) -> str:
        if m[1] not in variables:
            return m[0]
        texte = variables[m[1]][int(m[2] or 0) :]
        return texte[: int(m[3])] if m[3] else texte

    faits: dict[str, str] = {}
    lignes = plan.split(f'[{contexte}]')[1].split('\n[')[0]
    for application, donnees in re.findall(
        r'=> (?:[^,(]+,)+(\w+)\((.*)\)$', lignes, re.MULTILINE
    ):
        for forme, rendu in fonctions.items():
            donnees = donnees.replace(forme, rendu)
        donnees = re.sub(
            r'\$\{(\w+)(?::(-?\d+))?(?::(\d+))?\}', valeur, donnees
        )
        if application == 'Set':
            nom, _, rendu = donnees.partition('=')
            variables[nom] = rendu
        else:
            faits.setdefault(application, donnees)
    ident = faits['AudioSocket'].split(',')[0]
    return uuid.UUID(ident).bytes, Path(faits['MixMonitor'])


def _uuid(direction: str, phone: str) -> bytes:
    """L'UUID qu'écrit le plan d'appel d'Asterisk (kit/asterisk.py)."""
    return _asterisk(direction, phone)[0]


class _Appel(unittest.TestCase):
    def setUp(self) -> None:
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        root = Path(dossier.name)
        instance = root / 'instance.toml'
        instance.write_text('[features]\nphone_voice = true\n')
        patcher = mock.patch.dict(
            os.environ,
            {
                'SERGE_SYSTEM_ROOT': str(root),
                'SERGE_INSTANCE_FILE': str(instance),
            },
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.conn = open_db(default_canon_path())
        self.addCleanup(self.conn.close)
        set_heartbeat(self.conn, True)
        for canal in ('email', 'voice'):
            for borne in ('min', 'max'):
                set_setting(
                    self.conn,
                    f'channels.{canal}.reply_delay_{borne}_minutes',
                    0,
                    't',
                )
        self.conn.executescript(
            'INSERT INTO ventures(id, name, lifecycle, created_at, updated_at)'
            " VALUES('v1', 'Devis dictés', 'SMOKE_RUNNING', 't', 't');"
            'INSERT INTO product_sheets(id, venture_id, summary, created_at,'
            " updated_at) VALUES('ps1', 'v1', 'Dicter ses devis', 't', 't');"
            'INSERT INTO contacts(id, venture_id, display, funnel_state,'
            " created_at, updated_at) VALUES('c1', 'v1', 'Marc Durand',"
            " 'CONTACTING', 't', 't');"
            'INSERT INTO contact_addresses(contact_id, channel, value,'
            f" value_norm, created_at) VALUES('c1', 'phone', '{MARC}',"
            f" '{MARC}', 't');"
        )
        self.conn.commit()
        self.ledger = VoiceLedger(default_ledger_path())
        # La voix exige l'accord de la personne (garde-fous et pont).
        self.ledger.grant_consent(MARC, 'consent')
        self.composes: list[dict[str, str]] = []
        self.decision: dict[str, Any] = {
            'decision': 'allowed',
            'originated': True,
        }
        # Le pont est réel (numéro de la demande, délai de reprise, journal
        # des appels) ; seul « composer » est un faux.
        for cible, faux in (
            ('serge.channels.voice._bridge', self._pont),
            ('serge.voice.bridge.originate', self._composer),
        ):
            patcher = mock.patch(cible, side_effect=faux)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.mails: list[Outgoing] = []
        faux_mail = Adapter(
            'email',
            'E-mail',
            '',
            'email',
            'x.py',
            lambda m: self.mails.append(m) or f'<{m.touch_id}@serge>',
            lambda _m: '',
        )
        patcher = mock.patch.dict(ADAPTERS, {'email': faux_mail})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.modele = FauxModele()
        self.modele.reponse = {'reaction': 'intéressé', 'reply': SUITE}

    def _pont(
        self, path: str, payload: dict[str, str] | None = None
    ) -> dict[str, Any]:
        from urllib.parse import parse_qs, urlparse

        from serge.voice.bridge import originate_for_task

        if path.startswith('/calls'):
            task = parse_qs(urlparse(path).query)['task_id'][0]
            return {'calls': self.ledger.calls_for_task(task)}
        return originate_for_task(dict(payload or {}))

    def _composer(self, **demande: Any) -> dict[str, Any]:
        self.composes.append(demande)
        return {**self.decision, 'cdr_id': f'cdr_{len(self.composes)}'}

    def _un(self, sql: str, params: tuple = ()) -> tuple:
        return tuple(self.conn.execute(sql, params).fetchone())

    def _tous(self, sql: str) -> list[tuple]:
        return [tuple(row) for row in self.conn.execute(sql).fetchall()]

    def _envoi(self, ident: str, status: str = 'pending') -> None:
        moment = utcnow()
        self.conn.execute(
            'INSERT INTO touches(id, contact_id, venture_id, channel, address,'
            ' kind, status, subject, body, idempotency_key, created_at,'
            " updated_at) VALUES(?, 'c1', 'v1', 'voice', ?, 'first', ?,"
            " 'Vos devis', 'Présenter les devis dictés', ?, ?, ?)",
            (ident, MARC, status, ident, moment, moment),
        )
        self.conn.commit()

    def _vider(self, heure: str = MARDI_MIDI) -> None:
        with mock.patch('serge.guards.check.utcnow', return_value=heure):
            for _ in range(20):
                if (
                    process_one(self.conn, 'conversations', caller=self.modele)
                    is None
                ):
                    break
        echecs = self.conn.execute(
            "SELECT invocation_id, last_error FROM tasks WHERE status='failed'"
        ).fetchall()
        self.assertEqual([tuple(e) for e in echecs], [])

    def _envoyer(self, ident: str, heure: str = MARDI_MIDI) -> None:
        enqueue_task(self.conn, 'envoyer_message', {'touch_id': ident})
        self.conn.commit()
        self._vider(heure)


class AppelSortantTests(_Appel):
    def test_un_appel_part_avec_son_but_et_n_est_jamais_recompose(
        self,
    ) -> None:
        self._envoi('t1')
        self._envoyer('t1')
        self.assertEqual(
            [
                (c['request_id'], c['to_e164'], c['purpose'], c['message'])
                for c in self.composes
            ],
            [('t1.1', MARC, 'prospection', 'Présenter les devis dictés')],
        )
        self.assertEqual(
            self._un("SELECT status, external_ref FROM touches WHERE id='t1'"),
            ('sent', 'cdr_1'),
        )
        # Interrompu après avoir composé : le journal le sait.
        self._envoi('t2', status='sending')
        with self.ledger._connect() as journal:
            journal.execute(
                'INSERT INTO calls(request_id, cdr_id, direction, to_e164,'
                ' to_hash, cli, purpose, task_id, decision, reason, created_at)'
                " VALUES('t2.1', 'cdr_t2', 'outbound', ?, 'h', '', 'prospection',"
                " 't2', 'allowed', 'allowed', ?)",
                (MARC, utcnow()),
            )
        self._envoyer('t2')
        self.assertEqual(len(self.composes), 1)
        self.assertEqual(
            self._un("SELECT status, external_ref FROM touches WHERE id='t2'"),
            ('sent', 'cdr_t2'),
        )

    def test_hors_des_heures_l_appel_attend(self) -> None:
        self._envoi('t1')
        self._envoyer('t1', heure=DIMANCHE)
        self.assertEqual(self.composes, [])
        self.assertEqual(
            self._un("SELECT status FROM touches WHERE id='t1'"), ('pending',)
        )
        # Il reprendra le lundi suivant à 10 h, heure de Paris.
        self.assertEqual(
            self._un(
                'SELECT COUNT(*) FROM tasks'
                " WHERE invocation_id='envoyer_message' AND not_before=?",
                ('2026-09-07T08:00:00+00:00',),
            ),
            (1,),
        )

    def test_la_file_appels_coupee_serge_ne_compose_pas(self) -> None:
        """Le 1er décembre 2026, Julien a coupé la file « Appels » pour
        arrêter une campagne : Serge a continué de composer, et la personne
        qui décrochait tombait sur une ligne coupée. Un appel attend
        maintenant que la file soit rallumée."""
        self.conn.execute("UPDATE queues SET enabled=0 WHERE id='voice'")
        self._envoi('t1')
        self._envoyer('t1')
        self.assertEqual(self.composes, [])
        self.assertEqual(
            self._un("SELECT status, last_error FROM touches WHERE id='t1'"),
            ('pending', 'appel reporté : voice_queue_off'),
        )
        self.conn.execute("UPDATE queues SET enabled=1 WHERE id='voice'")
        self.conn.execute(
            "UPDATE tasks SET not_before='' WHERE status='ready'"
        )
        self.conn.commit()
        self._vider()
        self.assertEqual(len(self.composes), 1)

    def test_le_pont_qui_refuse_pour_un_temps_fait_attendre(self) -> None:
        self.decision = {'decision': 'denied', 'reason': 'already_in_progress'}
        self._envoi('t1')
        self._envoyer('t1')
        status, erreur = self._un(
            "SELECT status, last_error FROM touches WHERE id='t1'"
        )
        self.assertEqual(status, 'pending')
        self.assertIn('already_in_progress', erreur)
        (attente,) = self._un(
            "SELECT not_before FROM tasks WHERE status='ready'"
            " AND invocation_id='envoyer_message'"
        )
        self.assertGreater(attente, utcnow())
        # Un refus net (adresse bloquée par le pont) fait échouer l'envoi.
        self.decision = {'decision': 'denied', 'reason': 'blocklisted'}
        self._envoi('t2')
        self._envoyer('t2')
        self.assertEqual(
            self._un("SELECT status FROM touches WHERE id='t2'"), ('failed',)
        )


class AgentTests(_Appel):
    def test_l_agent_sait_a_qui_il_parle_et_note_l_e_mail(self) -> None:
        self._envoi('t1', status='sent')
        appel = start_call(self.conn, 'outbound', MARC, 'cdr_1', 't1')
        assert appel is not None
        consigne = instructions(self.conn, appel)
        for attendu in (
            'Tu es Serge, au téléphone',
            'Marc Durand',
            'Présenter les devis dictés',
            'Dicter ses devis',
        ):
            self.assertIn(attendu, consigne)
        noms = {t['name'] for t in tools(self.conn, appel)}
        self.assertLessEqual({'chercher_contact', 'noter_adresse'}, noms)
        resultat = json.loads(
            run_tool_call(
                self.conn,
                appel,
                'noter_adresse',
                json.dumps(
                    {
                        'contact_id': 'c1',
                        'channel': 'email',
                        'value': 'marc@exemple.fr',
                    }
                ),
            )
        )
        self.assertTrue(resultat['ok'])
        hear(appel, 'Serge', 'Bonjour Marc, ici Serge.')
        hear(appel, 'Contact', 'Envoyez-moi la doc à marc@exemple.fr.')
        finish_call(self.conn, appel)
        self.assertEqual(
            self._un(
                'SELECT contact_id, status, channel, native_type, body FROM inbound_events'
            ),
            (
                'c1',
                'attached',
                'voice',
                'call',
                'Serge : Bonjour Marc, ici Serge.\nContact : Envoyez-moi la doc à marc@exemple.fr.',
            ),
        )
        # La suite part par e-mail : Serge a maintenant l'adresse (Q83).
        self._vider()
        self.assertEqual(
            [(m.address, m.body.startswith(SUITE)) for m in self.mails],
            [('marc@exemple.fr', True)],
        )
        self.assertEqual(len(self.composes), 0)

    def test_l_agent_propose_l_e_mail_qu_il_a_et_note_la_correction(
        self,
    ) -> None:
        self.conn.execute(
            'INSERT INTO contact_addresses(contact_id, channel, value,'
            " value_norm, created_at) VALUES('c1', 'email',"
            " 'marc@exemple.com', 'marc@exemple.com', '2026-01-01')"
        )
        self._envoi('t1', status='sent')
        appel = start_call(self.conn, 'outbound', MARC, 'cdr_2', 't1')
        assert appel is not None
        self.assertIn('marc@exemple.com', instructions(self.conn, appel))
        # La personne corrige : l'ancienne adresse ne sert plus.
        resultat = json.loads(
            run_tool_call(
                self.conn,
                appel,
                'noter_adresse',
                json.dumps(
                    {
                        'contact_id': 'c1',
                        'channel': 'email',
                        'value': 'marc@exemple.fr',
                        'replaces': 'marc@exemple.com',
                    }
                ),
            )
        )
        self.assertEqual(
            (resultat['added'], resultat['replaced']), (True, True)
        )
        self.assertEqual(
            self._tous(
                "SELECT value, active FROM contact_addresses WHERE channel='email'"
                ' ORDER BY value'
            ),
            [('marc@exemple.com', 0), ('marc@exemple.fr', 1)],
        )
        # Revenue à la première adresse, la personne la réactive.
        run_tool_call(
            self.conn,
            appel,
            'noter_adresse',
            json.dumps(
                {
                    'contact_id': 'c1',
                    'channel': 'email',
                    'value': 'marc@exemple.com',
                    'replaces': 'marc@exemple.fr',
                }
            ),
        )
        self.assertEqual(
            self._tous(
                "SELECT value, active FROM contact_addresses WHERE channel='email'"
                ' ORDER BY value'
            ),
            [('marc@exemple.com', 1), ('marc@exemple.fr', 0)],
        )

    def test_un_appelant_reconnu_par_son_nom_n_entend_pas_d_adresse(
        self,
    ) -> None:
        self.conn.execute(
            'INSERT INTO contact_addresses(contact_id, channel, value,'
            " value_norm, created_at) VALUES('c1', 'email',"
            " 'marc@exemple.com', 'marc@exemple.com', '2026-01-01')"
        )
        appel = start_call(self.conn, 'inbound', '+33700000000', 'cdr_6')
        assert appel is not None
        self.assertNotIn('marc@exemple.com', instructions(self.conn, appel))

    def test_deux_appels_dans_la_meme_heure(self) -> None:
        """Les numéros du journal des appels commencent par la date et
        l'heure : le deuxième appel de la tranche horaire avait le même
        numéro de tâche que le premier, et mourait sans un mot."""
        premier = start_call(
            self.conn, 'inbound', MARC, 'cdr_20261008T163512_aaaaaaaaaaaa'
        )
        second = start_call(
            self.conn, 'inbound', MARC, 'cdr_20261008T164801_bbbbbbbbbbbb'
        )
        assert premier is not None and second is not None
        self.assertNotEqual(premier.task_id, second.task_id)

    def test_sans_e_mail_serge_rappelle(self) -> None:
        appel = start_call(self.conn, 'inbound', MARC, 'cdr_9')
        assert appel is not None
        hear(appel, 'Contact', 'Rappelez-moi pour le devis.')
        finish_call(self.conn, appel)
        self._vider()
        self.assertEqual(self.mails, [])
        self.assertEqual(
            [(c['to_e164'], c['purpose']) for c in self.composes],
            [(MARC, 'callback')],
        )

    def test_un_appelant_inconnu_reconnu_par_son_nom(self) -> None:
        appel = start_call(self.conn, 'inbound', '+33700000000', 'cdr_5')
        assert appel is not None
        self.assertNotIn('Marc Durand', instructions(self.conn, appel))
        trouve = json.loads(
            run_tool_call(
                self.conn, appel, 'chercher_contact', '{"query": "Durand"}'
            )
        )
        self.assertEqual(
            trouve['rows'],
            [
                {
                    'id': 'c1',
                    'name': 'Marc Durand',
                    'business': 'Devis dictés',
                    'stage': 'CONTACTING',
                }
            ],
        )
        hear(appel, 'Contact', 'Bonjour, c’est Marc Durand.')
        finish_call(self.conn, appel)
        self.assertEqual(
            self._un('SELECT contact_id, status FROM inbound_events'),
            ('c1', 'attached'),
        )
        # La tâche de l'appel garde son business : ses minutes y comptent.
        self.assertEqual(
            self._un(
                "SELECT value FROM task_params WHERE name='venture_id'"
                ' AND task_id=?',
                (appel.task_id,),
            ),
            ('v1',),
        )

    def test_la_file_appels_coupee_fait_taire_l_agent(self) -> None:
        self.conn.execute("UPDATE queues SET enabled=0 WHERE id='voice'")
        self.assertIsNone(start_call(self.conn, 'inbound', MARC, 'cdr_8'))

    def test_un_appel_coupe_par_un_redemarrage_est_clos(self) -> None:
        appel = start_call(self.conn, 'inbound', MARC, 'cdr_7')
        assert appel is not None
        self.assertEqual(close_interrupted_calls(self.conn), 1)
        self.assertEqual(
            self._un('SELECT status FROM tasks WHERE id=?', (appel.task_id,)),
            ('failed',),
        )
        # Comme toute tâche en échec, il prévient (décision Q142).
        self.assertEqual(
            self._un(
                "SELECT ref_id, state FROM tickets WHERE type='TACHE_ECHOUEE'"
            ),
            (appel.task_id, 'OPEN'),
        )

    def test_l_uuid_dit_le_sens_et_le_numero(self) -> None:
        self.assertEqual(
            peer_from_uuid(_uuid('outbound', MARC)), ('outbound', MARC)
        )
        self.assertEqual(
            peer_from_uuid(_uuid('inbound', '+18005551234')),
            ('inbound', '+18005551234'),
        )
        self.assertEqual(peer_from_uuid(b'x' * 16), ('', ''))


class PompeTests(_Appel):
    def _compose(self) -> None:
        """L'envoi « t1 » a fait composer le numéro de Marc : l'appel attend
        au journal que la personne décroche."""
        with self.ledger._connect() as journal:
            journal.execute(
                'INSERT INTO calls(request_id, cdr_id, direction, to_e164,'
                ' to_hash, cli, purpose, task_id, decision, reason, created_at)'
                " VALUES('t1.1', 'cdr_t1', 'outbound', ?, ?, '', 'prospection',"
                " 't1', 'allowed', 'allowed', ?)",
                (
                    MARC,
                    __import__('hashlib').sha256(MARC.encode()).hexdigest(),
                    datetime.now(UTC).isoformat(),
                ),
            )
        self._envoi('t1', status='sent')

    def _session(self, repliques: list[list[tuple[str, Any]]]) -> mock.Mock:
        """Un fournisseur qui écoute en continu, comme Phonic."""
        session = mock.Mock()
        session.ws.sock = mock.Mock()
        session.full_duplex = True
        session.pcm_rate = 8000
        session.poll.side_effect = repliques + [[]] * 1000
        return session

    def _decroche(
        self, session: mock.Mock, raccroche: Any = None, max_s: float = 8
    ) -> tuple[mock.Mock, float]:
        """Marc décroche l'appel de Serge et écoute. Il raccroche quand
        ``raccroche`` devient vrai ; sans lui, c'est Serge qui met fin à
        l'appel. Rend l'ouverture de la session et la durée de l'appel."""
        gauche, droite = socket.socketpair()

        def marc() -> None:
            droite.sendall(encode('uuid', _uuid('outbound', MARC)))
            droite.settimeout(0.02)
            fin = time.monotonic() + 5
            while True:
                # Le téléphone lit le son de Serge : sans lecture, la ligne
                # se remplit et plus rien n'est joué.
                try:
                    if not droite.recv(4096):
                        return
                except TimeoutError:
                    pass
                except OSError:
                    return
                if raccroche is not None and (
                    raccroche() or time.monotonic() >= fin
                ):
                    droite.sendall(encode('hangup'))
                    return

        threading.Thread(target=marc, daemon=True).start()
        debut = time.monotonic()
        with mock.patch(
            'serge.voice.s2s.open_session', return_value=session
        ) as ouvre:
            pump(gauche, max_s=max_s)
        droite.close()
        return ouvre, time.monotonic() - debut

    def _fil(self) -> str:
        """Ce que l'appel a laissé dans le fil de Marc."""
        conn = sqlite3.connect(default_canon_path())
        try:
            row = conn.execute(
                "SELECT body FROM inbound_events WHERE external_ref='cdr_t1'"
            ).fetchone()
        finally:
            conn.close()
        return str(row[0]) if row else ''

    def _regler(self, nom: str, valeur: int) -> None:
        self.conn.execute(
            'UPDATE invocation_settings SET value=? WHERE name=?'
            " AND invocation_id='parler_au_telephone'",
            (str(valeur), nom),
        )
        self.conn.commit()

    def test_raccrocher_pendant_la_presentation_desinscrit(self) -> None:
        """Appels du 1er décembre 2026 : trois personnes ont dit « allô »
        et raccroché pendant que Serge se présentait ; il les a rappelées
        dix minutes plus tard. La transcription dit maintenant comment
        l'appel s'est fini, et « Traiter une réponse » y lit une
        désinscription : plus aucun appel (décision Q133)."""
        self._compose()
        session = self._session(
            [
                # Phonic donne ce que dit la personne mot par mot.
                [('heard', 'Oui,'), ('heard', 'allô ?')],
                [
                    ('transcript_delta', 'Bonjour monsieur Durand, '),
                    ('audio', VOIX),
                ],
                [
                    ('transcript_delta', 'c’est Serge, l’assistant IA'),
                    ('audio', VOIX),
                ],
            ]
        )
        self._decroche(session, lambda: session.poll.call_count >= 5)
        # Marc a parlé le premier : Serge lui répond de lui-même.
        session.inject_text.assert_not_called()
        self.assertRegex(
            self._fil(),
            r'^Contact : Oui, allô \?\n'
            r'Serge : Bonjour monsieur Durand, c’est Serge, l’assistant IA…\n'
            r"\(Fin de l'appel après \d+ secondes : la personne a raccroché"
            r' pendant que Serge se présentait\.\)$',
        )
        self.modele.reponse = {'reaction': 'désinscription', 'reply': ''}
        self._vider()
        self.assertEqual(
            self._un("SELECT funnel_state FROM contacts WHERE id='c1'"),
            ('OPTED_OUT',),
        )
        self.assertEqual(self._un('SELECT COUNT(*) FROM blocklist'), (1,))
        self.assertEqual(self.composes, [])
        self.assertEqual(self.mails, [])

    def test_sur_un_repondeur_serge_laisse_un_message_et_raccroche(
        self,
    ) -> None:
        """Appels du 1er décembre 2026 : sur un répondeur, Serge restait en
        ligne jusqu'à la durée maximale (3 minutes). Son outil
        « Raccrocher » coupe la ligne une fois son message dit. Phonic
        demande l'outil au début du message : la ligne était coupée huit
        secondes après, au milieu d'une phrase (« vous pouvez me rappeler
        à… »). Elle l'est maintenant quand plus personne n'a dit un mot
        depuis « silence_au_revoir_secondes » (décision Q135)."""
        self._compose()
        self._regler('silence_au_revoir_secondes', 1)
        session = self._session(
            [
                [
                    (
                        'heard',
                        'Messagerie Orange, bonjour. Laissez votre message.',
                    )
                ],
                [RACCROCHER],
                # Le message dure une seconde et demie après la demande.
                *[[('transcript_delta', 'mot '), ('audio', VOIX)]] * 30,
                [
                    ('transcript', 'Bonjour, c’est Serge. Rappelez-moi.'),
                    ('done', {}),
                ],
            ]
        )
        _ouvre, duree = self._decroche(session)
        self.assertGreater(duree, 2.4)
        self.assertLess(duree, 5)
        self.assertEqual(
            json.loads(session.send_tool_output.call_args[0][1]), {'ok': True}
        )
        self.assertRegex(
            self._fil(),
            r"Rappelez-moi\.\n\(Fin de l'appel après \d+ secondes :"
            r' Serge a raccroché\.\)$',
        )
        # Un répondeur : ni e-mail ni rappel.
        self.modele.reponse = {'reaction': 'absence', 'reply': ''}
        self._vider()
        self.assertEqual((self.composes, self.mails), ([], []))
        with self.ledger._connect() as journal:
            texte = journal.execute(
                "SELECT transcript FROM calls WHERE cdr_id='cdr_t1'"
            ).fetchone()[0]
        self.assertIn('Serge a raccroché', texte)

    def test_serge_dit_au_revoir_apres_avoir_demande_a_raccrocher(
        self,
    ) -> None:
        """La demande de raccrocher peut arriver avant l'au revoir, après
        un temps de réflexion du modèle : la ligne n'est coupée qu'une fois
        l'au revoir dit."""
        self._compose()
        self._regler('silence_au_revoir_secondes', 1)
        session = self._session(
            [
                [('heard', 'Non merci.')],
                *[[]] * 25,
                [RACCROCHER],
                *[[]] * 5,
                *[[('transcript_delta', 'mot '), ('audio', VOIX)]] * 5,
                [('transcript', 'Très bien, bonne journée.'), ('done', {})],
            ]
        )
        self._decroche(session)
        self.assertRegex(
            self._fil(),
            r'^Contact : Non merci\.\nSerge : Très bien, bonne journée\.\n'
            r"\(Fin de l'appel après \d+ secondes : Serge a raccroché\.\)$",
        )

    def test_quand_plus_personne_ne_parle_serge_raccroche(self) -> None:
        """Appels du 1er décembre 2026 : trois lignes restées muettes après
        la présentation de Serge ont fait désinscrire la personne, alors
        que rien ne dit qu'elle l'a entendu. C'est une absence : elle reste
        dans la prospection (décision Q135)."""
        self._compose()
        self._regler('silence_max_secondes', 1)
        session = self._session(
            [[('transcript', 'Vous avez une minute ?'), ('done', {})]]
        )
        _ouvre, duree = self._decroche(session)
        self.assertLess(duree, 4)
        self.assertRegex(
            self._fil(), r'plus personne ne parlait, Serge a raccroché\.\)$'
        )
        consigne = self._un(
            "SELECT prompt FROM invocations WHERE id='traiter_reponse'"
        )[0]
        self.assertIn(
            'Un appel\n  fini parce que plus personne ne parlait est une'
            ' absence',
            consigne,
        )
        self.assertIn("c'est elle qui a raccroché", consigne)
        self.modele.reponse = {'reaction': 'absence', 'reply': ''}
        self._vider()
        self.assertEqual(
            self._un("SELECT funnel_state FROM contacts WHERE id='c1'"),
            ('CONTACTING',),
        )
        self.assertEqual(self._un('SELECT COUNT(*) FROM blocklist'), (0,))
        self.assertEqual((self.composes, self.mails), ([], []))

    def test_serge_laisse_dire_allo_avant_de_parler(self) -> None:
        """Serge parlait dès le décroché, par-dessus le « allô » de la
        personne. Il lui laisse maintenant « attente_allo_secondes » ; sans
        un mot d'elle, il commence. Un appel sans un mot ne laisse rien
        dans le fil."""
        self._compose()
        self._regler('attente_allo_secondes', 1)
        session = self._session([])
        ouvre, duree = self._decroche(
            session, lambda: session.inject_text.called
        )
        self.assertGreater(duree, 1)
        debut = session.inject_text.call_args[0][0]
        self.assertIn('Vous avez une minute ?', debut)
        self.assertIn('assistant IA', debut)
        # Ce texte est aussi dans ses instructions : il sait quoi répondre
        # à la personne qui parle la première.
        self.assertIn(debut, ouvre.call_args[0][1])
        self.assertEqual(self._fil(), '')

    def test_un_appel_complet_par_la_pompe(self) -> None:
        self._compose()
        session = mock.Mock()
        session.ws.sock = mock.Mock()
        session.poll.side_effect = [
            [('transcript', 'Bonjour Marc, ici Serge.')],
            [('heard', 'Oui, envoyez la doc à marc@exemple.fr.')],
            [
                (
                    'tool',
                    {
                        'call_id': 'o1',
                        'name': 'noter_adresse',
                        'arguments': json.dumps(
                            {
                                'contact_id': 'c1',
                                'channel': 'email',
                                'value': 'marc@exemple.fr',
                            }
                        ),
                    },
                )
            ],
        ] + [[]] * 1000
        gauche, droite = socket.socketpair()

        def raccrocher() -> None:
            droite.sendall(encode('uuid', _uuid('outbound', MARC)))
            # On raccroche une fois le résultat de l'outil rendu à l'agent.
            fin = time.monotonic() + 5
            while (
                not session.send_tool_output.called and time.monotonic() < fin
            ):
                time.sleep(0.02)
            droite.sendall(encode('hangup'))

        threading.Thread(target=raccrocher, daemon=True).start()
        with mock.patch(
            'serge.voice.s2s.open_session', return_value=session
        ) as ouvre:
            pump(gauche, max_s=8)
        droite.close()
        consigne = ouvre.call_args[0][1]
        self.assertIn('Présenter les devis dictés', consigne)
        # Un fournisseur qui n'écoute pas pendant le bonjour (xAI, OpenAI) :
        # Serge parle le premier, sans attendre.
        self.assertIn(
            'Vous avez une minute ?', session.inject_text.call_args[0][0]
        )
        sortie = session.send_tool_output.call_args[0]
        self.assertEqual(
            (sortie[0], json.loads(sortie[1])['ok']), ('o1', True)
        )
        conn = sqlite3.connect(default_canon_path())
        try:
            body = conn.execute(
                "SELECT body FROM inbound_events WHERE external_ref='cdr_t1'"
            ).fetchone()[0]
            adresse = conn.execute(
                "SELECT value FROM contact_addresses WHERE channel='email'"
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertRegex(
            body,
            r'^Serge : Bonjour Marc, ici Serge\.\n'
            r'Contact : Oui, envoyez la doc à marc@exemple\.fr\.\n'
            r"\(Fin de l'appel après \d+ secondes : la personne a raccroché\.\)$",
        )
        self.assertEqual(adresse, 'marc@exemple.fr')
        with self.ledger._connect() as journal:
            issue = journal.execute(
                "SELECT outcome, claimed_at<>'' FROM calls WHERE cdr_id='cdr_t1'"
            ).fetchone()
        self.assertEqual(tuple(issue), ('completed', 1))

    def _ecoute(self) -> tuple[dict[str, Any], str]:
        """Marc décroche, Serge dit bonjour, Marc raccroche. Rend l'appel
        tel que la page Voix de Mission Control le montre, et le journal du
        pont."""
        self._compose()
        session = self._session([[('transcript', 'Bonjour.'), ('done', {})]])
        with contextlib.redirect_stderr(io.StringIO()) as journal:
            self._decroche(session, lambda: session.poll.call_count >= 2)
        appels = project_cdr_appels(self.conn, {}, utcnow())['calls']
        self.assertEqual([a['cdr_id'] for a in appels], ['cdr_t1'])
        return appels[0], journal.getvalue()

    def test_l_enregistrement_d_un_appel_s_ecoute_dans_mission_control(
        self,
    ) -> None:
        """Campagne du 1er décembre 2026 : Asterisk enregistrait les appels
        en voix directe, mais le journal des appels ne gardait pas le chemin
        du fichier. La page Voix répondait « Enregistrement audio
        introuvable » et il fallait copier les .wav à la main. Le plan
        d'appel donne à l'enregistrement le nom de l'appel, que le pont
        reçoit : le journal garde son chemin et la page Voix le propose."""
        _ident, fichier = _asterisk('outbound', MARC)
        self.assertEqual(
            fichier,
            system_root()
            / 'state/voice/records/5e7e2612-0114-3055-2000-033612345678.wav',
        )
        fichier.parent.mkdir(parents=True, exist_ok=True)
        fichier.write_bytes(b'RIFF les deux voix')
        appel, journal = self._ecoute()
        self.assertTrue(appel['has_recording'])
        self.assertEqual(
            appel['audio_url'], '/owner/api/voice/audio?cdr=cdr_t1'
        )
        # La route audio sert le fichier dont le journal garde le chemin.
        with self.ledger._connect() as appels:
            chemin = appels.execute(
                "SELECT recording_path FROM calls WHERE cdr_id='cdr_t1'"
            ).fetchone()[0]
        self.assertEqual(chemin, str(fichier))
        self.assertNotIn('enregistrement introuvable', journal)

    def test_sans_fichier_le_journal_ne_garde_aucun_chemin(self) -> None:
        """Asterisk n'a rien écrit sous le nom de l'appel (un plan d'appel
        d'avant ce changement, un disque plein) : le pont le dit dans son
        journal, et la page Voix ne propose pas une écoute qui échouerait."""
        appel, journal = self._ecoute()
        self.assertFalse(appel['has_recording'])
        self.assertEqual(appel['audio_url'], '')
        self.assertIn(
            'voice-s2s: enregistrement introuvable'
            ' (5e7e2612-0114-3055-2000-033612345678.wav)',
            journal,
        )

    def _micro(self, duplex: bool) -> int:
        """Un appel entrant où le fournisseur envoie du son sans arrêt (comme
        Phonic, silences compris) : combien de morceaux du micro lui
        parviennent pendant que la personne parle."""
        import base64

        session = mock.Mock()
        session.ws.sock = mock.Mock()
        session.full_duplex = duplex
        session.pcm_rate = 8000
        son = base64.b64encode(b'\x00\x10' * 640).decode()
        session.poll.side_effect = [[('audio', son)]] * 1000
        gauche, droite = socket.socketpair()
        voix = b'\x00\x40\x00\xc0' * 80  # 20 ms de « parole » à 8 kHz

        def parler() -> None:
            droite.sendall(encode('uuid', _uuid('inbound', MARC)))
            time.sleep(0.3)
            for _ in range(25):
                droite.sendall(encode('audio', voix))
                time.sleep(0.02)
            droite.sendall(encode('hangup'))

        threading.Thread(target=parler, daemon=True).start()
        with mock.patch('serge.voice.s2s.open_session', return_value=session):
            pump(gauche, max_s=4)
        droite.close()
        return session.send_audio.call_count

    def test_phonic_entend_pendant_que_serge_parle(self) -> None:
        """Décision Q125, appel du 28 novembre 2026 : Phonic envoie du son
        en continu, donc le son de Serge n'est jamais fini de jouer. Le
        micro reste ouvert pour un fournisseur en duplex intégral ; pour
        xAI et OpenAI, il attend toujours la fin du son de Serge."""
        self.assertGreater(self._micro(duplex=True), 10)
        self.assertEqual(self._micro(duplex=False), 0)


if __name__ == '__main__':
    unittest.main()
