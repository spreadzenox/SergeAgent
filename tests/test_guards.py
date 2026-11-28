#!/usr/bin/env python3
"""Guards: idempotence, blocklist, consent, quota 30j, messages sur 24 h,
fenêtres voix."""

from __future__ import annotations

import json
import sqlite3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from serge.db.boot import init_schema  # noqa: E402
from serge.guards import Reason, check  # noqa: E402
from serge.policy import load_policy  # noqa: E402
from serge.privacy import subject_hash  # noqa: E402

# Mardi 2026-09-08 12:30 Paris (fenêtre légale), dimanche 06 (fermé).
TUESDAY = '2026-09-08T10:30:00+00:00'
SUNDAY = '2026-09-06T10:30:00+00:00'

POLICY = {
    'consent': {'opt_in_channels': ['voice', 'sms']},
    'contacts': {'max_messages_24h': 3},
    'calling_zones': {
        'default': 'FR',
        'FR': {
            'contact_per_30d': 4,
            'call_days': ['lun', 'mar', 'mer', 'jeu', 'ven'],
            'call_windows': [[10, 0, 13, 0], [14, 0, 20, 0]],
        },
    },
}


def _digest(subject: str) -> str:
    return subject_hash(subject)


class GuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.connection = sqlite3.connect(':memory:')
        init_schema(self.connection)
        self.connection.commit()

    def tearDown(self) -> None:
        self.connection.close()

    def _touch(self, key: str, contact: str, created: str) -> None:
        self.connection.execute(
            'INSERT INTO touches(id, campaign_id, contact_id, channel,'
            ' status, idempotency_key, created_at, updated_at)'
            ' VALUES(?,?,?,?,?,?,?,?)',
            (key, 'c1', contact, 'email', 'sent', key, created, created),
        )
        self.connection.commit()

    def _consent(self, channel: str, subject: str, revoked: str = '') -> None:
        self.connection.execute(
            'INSERT INTO consents(id, channel, subject_hash, basis,'
            ' granted_at, revoked_at) VALUES(?,?,?,?,?,?)',
            (
                f'{channel}:{subject}',
                channel,
                _digest(subject),
                'contract',
                TUESDAY,
                revoked,
            ),
        )
        self.connection.commit()

    def _block(self, channel: str, subject: str) -> None:
        self.connection.execute(
            'INSERT INTO blocklist(id, channel, subject_hash, reason,'
            ' added_at) VALUES(?,?,?,?,?)',
            (
                f'{channel}:{subject}',
                channel,
                _digest(subject),
                'owner',
                TUESDAY,
            ),
        )
        self.connection.commit()

    def test_ok_email_sans_consentement(self) -> None:
        verdict = check(
            self.connection,
            POLICY,
            {
                'channel': 'email',
                'subject': 'Lead@Example.com',
                'idempotency_key': 'k-ok',
                'contact_id': 'p1',
            },
            TUESDAY,
        )
        self.assertTrue(verdict.allowed)
        self.assertEqual(verdict.reason, Reason.OK)

    def test_duplicata_idempotent(self) -> None:
        self._touch('k-dup', 'p1', TUESDAY)
        verdict = check(
            self.connection,
            POLICY,
            {
                'channel': 'email',
                'subject': 'a@b.c',
                'idempotency_key': 'k-dup',
            },
            TUESDAY,
        )
        self.assertFalse(verdict.allowed)
        self.assertEqual(verdict.reason, Reason.DUPLICATE_IDEMPOTENT)
        self.assertTrue(verdict.duplicate)

    def test_blocklist_canal_et_globale(self) -> None:
        self._block('email', 'spam@x.io')
        self._block('*', 'global@y.io')
        for subject in ('spam@x.io', 'global@y.io'):
            verdict = check(
                self.connection,
                POLICY,
                {
                    'channel': 'email',
                    'subject': subject,
                    'idempotency_key': f'k-{subject}',
                },
                TUESDAY,
            )
            self.assertEqual(verdict.reason, Reason.BLOCKLISTED, subject)
            self.assertFalse(verdict.allowed)

    def test_consentement_opt_in_voix(self) -> None:
        action = {
            'channel': 'voice',
            'subject': '+33612345678',
            'idempotency_key': 'k-v',
        }
        self.assertEqual(
            check(self.connection, POLICY, action, TUESDAY).reason,
            Reason.NO_CONSENT,
        )
        self._consent('voice', '+33612345678')
        self.assertTrue(
            check(self.connection, POLICY, action, TUESDAY).allowed
        )
        self._consent('voice', '+33699999999', revoked=TUESDAY)
        action2 = dict(action)
        action2['subject'] = '+33699999999'
        action2['idempotency_key'] = 'k-v2'
        self.assertEqual(
            check(self.connection, POLICY, action2, TUESDAY).reason,
            Reason.NO_CONSENT,
        )

    def test_quota_contact_30j(self) -> None:
        for index in range(4):
            self._touch(f'k-q{index}', 'p9', TUESDAY)
        verdict = check(
            self.connection,
            POLICY,
            {
                'channel': 'email',
                'subject': 'q@x.io',
                'idempotency_key': 'k-q9',
                'contact_id': 'p9',
            },
            TUESDAY,
        )
        self.assertEqual(verdict.reason, Reason.QUOTA_CONTACT_30D)
        self.assertTrue(verdict.retry_at)
        # Touches anciennes (> 30j) : ne comptent pas.
        self._touch('k-old', 'p8', '2026-01-01T00:00:00+00:00')
        verdict = check(
            self.connection,
            POLICY,
            {
                'channel': 'email',
                'subject': 'o@x.io',
                'idempotency_key': 'k-o8',
                'contact_id': 'p8',
            },
            TUESDAY,
        )
        self.assertTrue(verdict.allowed)

    def test_trop_de_messages_en_24h(self) -> None:
        """Une conversation qui tourne en rond : au-delà de 3 messages de
        Serge en 24 heures au même contact, réponses comprises, plus rien ne
        part (lot 10 bis). Un message parti il y a plus de 24 heures ne
        compte pas."""
        for index, sent in enumerate(
            (
                '2026-09-08T09:00:00+00:00',
                '2026-09-08T09:20:00+00:00',
                '2026-09-06T09:40:00+00:00',
            )
        ):
            self.connection.execute(
                'INSERT INTO touches(id, campaign_id, contact_id, channel,'
                ' kind, status, idempotency_key, sent_at, created_at,'
                " updated_at) VALUES(?, 'c1', 'p7', 'email', 'reply', 'sent',"
                ' ?, ?, ?, ?)',
                (f'k-r{index}', f'k-r{index}', sent, sent, sent),
            )
        reply = {
            'channel': 'email',
            'subject': 'r@x.io',
            'idempotency_key': 'k-r9',
            'contact_id': 'p7',
            'kind': 'reply',
        }
        self.assertTrue(check(self.connection, POLICY, reply, TUESDAY).allowed)
        self.connection.execute(
            "UPDATE touches SET sent_at='2026-09-08T10:00:00+00:00'"
            " WHERE id='k-r2'"
        )
        verdict = check(self.connection, POLICY, reply, TUESDAY)
        self.assertEqual(verdict.reason, Reason.QUOTA_CONTACT_24H)

    def test_fenetres_voix(self) -> None:
        self._consent('voice', '+33612345678')
        action = {
            'channel': 'voice',
            'subject': '+33612345678',
            'idempotency_key': 'k-w',
        }
        self.assertTrue(
            check(self.connection, POLICY, action, TUESDAY).allowed
        )
        action2 = dict(action)
        action2['idempotency_key'] = 'k-w2'
        verdict = check(self.connection, POLICY, action2, SUNDAY)
        self.assertEqual(verdict.reason, Reason.OUTSIDE_WINDOW)
        # L'appel attend le lundi à 10 h, heure de Paris (Q83).
        self.assertEqual(verdict.retry_at, '2026-09-07T08:00:00+00:00')

    def test_canal_inconnu_refuse(self) -> None:
        verdict = check(
            self.connection,
            POLICY,
            {
                'channel': 'pigeon',
                'subject': 'x',
                'idempotency_key': 'k-p',
            },
            TUESDAY,
        )
        self.assertEqual(verdict.reason, Reason.UNKNOWN_CHANNEL)
        self.assertFalse(verdict.allowed)

    def test_policy_reelle_fournit_consent_et_cap(self) -> None:
        policy = load_policy()
        # La voix ne demande plus d'accord par défaut (décision Q125).
        self.assertEqual(
            policy['consent']['opt_in_channels'], ['sms', 'whatsapp']
        )
        self.assertEqual(policy['calling_zones']['FR']['contact_per_30d'], 4)
        verdict = check(
            self.connection,
            policy,
            {
                'channel': 'email',
                'subject': 'real@x.io',
                'idempotency_key': 'k-real',
            },
            TUESDAY,
        )
        self.assertTrue(verdict.allowed)

    def test_verdict_journalise_sans_pii(self) -> None:
        check(
            self.connection,
            POLICY,
            {
                'channel': 'email',
                'subject': 'Lead@Example.com',
                'idempotency_key': 'k-log',
                'contact_id': 'p1',
            },
            TUESDAY,
        )
        check(
            self.connection,
            POLICY,
            {
                'channel': 'voice',
                'subject': '+33612345678',
                'idempotency_key': 'k-log2',
            },
            TUESDAY,
        )
        self.connection.commit()
        rows = self.connection.execute(
            "SELECT payload_json FROM events WHERE type='guard'"
        ).fetchall()
        self.assertEqual(len(rows), 2)
        first = json.loads(rows[0][0])
        self.assertEqual((first['allowed'], first['code']), (True, 'OK'))
        self.assertEqual(first['subject_hash'], _digest('Lead@Example.com'))
        second = json.loads(rows[1][0])
        self.assertEqual(
            (second['allowed'], second['code']), (False, 'NO_CONSENT')
        )
        blob = ' '.join(row[0] for row in rows)
        self.assertNotIn('Lead@Example.com', blob)
        self.assertNotIn('+33612345678', blob)


if __name__ == '__main__':
    unittest.main()
