#!/usr/bin/env python3
"""Voice broker: fail-closed policy, quotas, consent, idempotency."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from zoneinfo import ZoneInfo

from serge.coupe_circuit import set_heartbeat  # noqa: E402
from serge.db.store import open_db  # noqa: E402
from serge.policy_store import set_setting  # noqa: E402
from serge.voice import (  # noqa: E402
    CallHours,
    VoiceBrokerDenied,
    VoiceLedger,
    VoicePolicy,
    easter_sunday,
    french_holidays,
    next_legal_moment,
    within_legal_hours,
)

CLI = '+33162000001'
TO = '+33612345678'

# Tuesday 2026-09-08 10:30 UTC = 12:30 Paris (CEST), inside window.
TUESDAY_NOON = datetime(2026, 9, 8, 10, 30, tzinfo=UTC)


def _policy(**overrides) -> VoicePolicy:
    base = {
        'mode': 'live',
        'mandate_outbound_allowed': True,
        'mandate_inbound_allowed': True,
        'external_actions': True,
        'cli_expected': CLI,
    }
    base.update(overrides)
    return VoicePolicy(**base)


class VoiceBrokerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.canon = Path(self.tmp.name) / 'canon.db'
        self.ledger = VoiceLedger(Path(self.tmp.name) / 'voice.db', self.canon)
        self._demarrer(True)

    def _demarrer(self, marche: bool) -> None:
        conn = open_db(self.canon)
        set_heartbeat(conn, marche)
        conn.commit()
        conn.close()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _allowed_call(self, to: str = TO, request_id: str = 'req_1') -> dict:
        self.ledger.grant_consent(to, 'contract')
        return self.ledger.request_call(
            _policy(),
            request_id=request_id,
            to_e164=to,
            cli=CLI,
            purpose='contract',
            now=TUESDAY_NOON,
        )

    def test_easter_and_movable_holidays(self) -> None:
        self.assertEqual(easter_sunday(2025), date(2025, 4, 20))
        self.assertEqual(easter_sunday(2026), date(2026, 4, 5))
        holidays = french_holidays(2026)
        self.assertIn(date(2026, 4, 6), holidays)  # Easter Monday
        self.assertIn(date(2026, 5, 14), holidays)  # Ascension
        self.assertIn(date(2026, 5, 25), holidays)  # Whit Monday
        self.assertIn(date(2026, 5, 1), holidays)
        self.assertIn(date(2026, 7, 14), holidays)

    def test_legal_hours_windows(self) -> None:
        paris = ZoneInfo('Europe/Paris')
        heures = CallHours(
            days=frozenset(range(5)),
            windows=((10, 0, 13, 0), (14, 0, 20, 0)),
        )
        self.assertTrue(
            within_legal_hours(TUESDAY_NOON.astimezone(paris), heures)
        )
        early = datetime(2026, 9, 8, 5, 0, tzinfo=UTC)  # 07:00 Paris
        self.assertFalse(within_legal_hours(early.astimezone(paris), heures))
        lunch = datetime(2026, 9, 8, 11, 30, tzinfo=UTC)  # 13:30 Paris
        self.assertFalse(within_legal_hours(lunch.astimezone(paris), heures))
        saturday = datetime(2026, 9, 12, 10, 0, tzinfo=UTC)
        self.assertFalse(
            within_legal_hours(saturday.astimezone(paris), heures)
        )
        may_day = datetime(2026, 5, 1, 10, 0, tzinfo=UTC)
        self.assertFalse(within_legal_hours(may_day.astimezone(paris), heures))
        # Le prochain créneau : après le déjeuner, puis le lundi 4 mai (le
        # vendredi 1er mai est férié, le week-end n'est pas permis).
        self.assertEqual(
            next_legal_moment(lunch.astimezone(paris), heures).hour, 14
        )
        self.assertEqual(
            next_legal_moment(may_day.astimezone(paris), heures).isoformat(),
            '2026-05-04T10:00:00+02:00',
        )

    def test_happy_path_allowed(self) -> None:
        result = self._allowed_call()
        self.assertEqual(result['decision'], 'allowed')
        self.assertTrue(result['cdr_id'].startswith('cdr_'))
        self.assertFalse(result['duplicate'])

    def test_serge_arrete_refuse_tout_appel(self) -> None:
        self._demarrer(False)
        result = self._allowed_call()
        self.assertEqual(result['decision'], 'denied')
        self.assertEqual(result['reason'], 'serge_arrete')

    def test_sandbox_external_mandate_deny(self) -> None:
        self.ledger.grant_consent(TO, 'contract')
        for overrides, reason in (
            ({'mode': 'sandbox'}, 'sandbox_no_outbound'),
            ({'external_actions': False}, 'external_actions_disabled'),
            ({'mandate_outbound_allowed': False}, 'mandate_deny'),
        ):
            result = self.ledger.request_call(
                _policy(**overrides),
                request_id=f'req_{reason}',
                to_e164=TO,
                cli=CLI,
                purpose='contract',
                now=TUESDAY_NOON,
            )
            self.assertEqual(result['decision'], 'denied', overrides)
            self.assertEqual(result['reason'], reason)

    def test_cli_must_be_locked_npv(self) -> None:
        self.ledger.grant_consent(TO, 'contract')
        result = self.ledger.request_call(
            _policy(),
            request_id='req_cli',
            to_e164=TO,
            cli='+33600000001',
            purpose='contract',
            now=TUESDAY_NOON,
        )
        self.assertEqual(result['reason'], 'cli_not_locked_npv')

    def _accord_pour_la_voix(self, demande: bool) -> None:
        conn = open_db(self.canon)
        canaux = (
            ['voice', 'sms', 'whatsapp'] if demande else ['sms', 'whatsapp']
        )
        self.assertEqual(
            set_setting(conn, 'consent.opt_in_channels', canaux, by='test'), ''
        )
        conn.commit()
        conn.close()

    def test_sans_accord_demande_un_appel_part(self) -> None:
        """La voix n'est pas dans « Canaux où il faut un oui explicite »
        (le réglage de départ, Q126) : Serge appelle sans accord préalable ;
        la liste d'opposition tient toujours."""
        self._accord_pour_la_voix(False)
        result = self.ledger.request_call(
            _policy(),
            request_id='req_sans_accord',
            to_e164=TO,
            cli=CLI,
            purpose='prospection',
            now=TUESDAY_NOON,
        )
        self.assertEqual(result['decision'], 'allowed')
        self.ledger.block(TO, 'bloctel')
        result = self.ledger.request_call(
            _policy(),
            request_id='req_oppose',
            to_e164=TO,
            cli=CLI,
            purpose='prospection',
            now=TUESDAY_NOON,
        )
        self.assertEqual(result['reason'], 'blocklisted')

    def test_consent_required_and_revocable(self) -> None:
        self._accord_pour_la_voix(True)
        result = self.ledger.request_call(
            _policy(),
            request_id='req_noconsent',
            to_e164=TO,
            cli=CLI,
            purpose='prospection',
            now=TUESDAY_NOON,
        )
        self.assertEqual(result['reason'], 'no_consent_or_contract')
        self.ledger.grant_consent(TO, 'consent')
        result = self.ledger.request_call(
            _policy(),
            request_id='req_consented',
            to_e164=TO,
            cli=CLI,
            purpose='prospection',
            now=TUESDAY_NOON,
        )
        self.assertEqual(result['decision'], 'allowed')
        self.ledger.revoke_consent(TO)
        self.ledger.record_outcome(result['cdr_id'], outcome='completed')
        result = self.ledger.request_call(
            _policy(),
            request_id='req_revoked',
            to_e164=TO,
            cli=CLI,
            purpose='prospection',
            now=TUESDAY_NOON,
        )
        self.assertEqual(result['reason'], 'no_consent_or_contract')

    def test_blocklist_denies(self) -> None:
        self.ledger.grant_consent(TO, 'contract')
        self.ledger.block(TO, 'bloctel')
        result = self.ledger.request_call(
            _policy(),
            request_id='req_blocked',
            to_e164=TO,
            cli=CLI,
            purpose='contract',
            now=TUESDAY_NOON,
        )
        self.assertEqual(result['reason'], 'blocklisted')
        self.ledger.unblock(TO)
        result = self.ledger.request_call(
            _policy(),
            request_id='req_unblocked',
            to_e164=TO,
            cli=CLI,
            purpose='contract',
            now=TUESDAY_NOON,
        )
        self.assertEqual(result['decision'], 'allowed')

    def test_outside_hours_denies(self) -> None:
        self.ledger.grant_consent(TO, 'contract')
        night = datetime(2026, 9, 8, 5, 0, tzinfo=UTC)
        result = self.ledger.request_call(
            _policy(),
            request_id='req_night',
            to_e164=TO,
            cli=CLI,
            purpose='contract',
            now=night,
        )
        self.assertEqual(result['reason'], 'outside_legal_hours')

    def _regler(self, ident: str, value: int) -> None:
        """Change un réglage comme la page Policy de Mission Control."""
        conn = open_db(self.canon)
        self.assertEqual(set_setting(conn, ident, value, 'mc'), '')
        conn.commit()
        conn.close()

    def test_recipient_quota_30d(self) -> None:
        # 4 appels au plus à une même personne sur 30 jours (page Policy).
        self.ledger.grant_consent(TO, 'contract')
        for index in range(4):
            result = self.ledger.request_call(
                _policy(),
                request_id=f'req_q{index}',
                to_e164=TO,
                cli=CLI,
                purpose='contract',
                now=TUESDAY_NOON,
            )
            self.assertEqual(result['decision'], 'allowed', index)
            self.ledger.record_outcome(result['cdr_id'], outcome='completed')
        fifth = self.ledger.request_call(
            _policy(),
            request_id='req_q4',
            to_e164=TO,
            cli=CLI,
            purpose='contract',
            now=TUESDAY_NOON,
        )
        self.assertEqual(fifth['reason'], 'recipient_quota_30d')
        # Le réglage changé dans Mission Control vaut pour l'appel suivant.
        self._regler('calling_zones.FR.contact_per_30d', 5)
        sixth = self.ledger.request_call(
            _policy(),
            request_id='req_q5',
            to_e164=TO,
            cli=CLI,
            purpose='contract',
            now=TUESDAY_NOON,
        )
        self.assertEqual(sixth['decision'], 'allowed')

    def test_daily_quota(self) -> None:
        self._regler('channels.voice.max_per_day', 1)
        policy = _policy()
        self.ledger.grant_consent(TO, 'contract')
        self.ledger.grant_consent('+33612345679', 'contract')
        first = self.ledger.request_call(
            policy,
            request_id='req_d1',
            to_e164=TO,
            cli=CLI,
            purpose='contract',
            now=TUESDAY_NOON,
        )
        self.assertEqual(first['decision'], 'allowed')
        self.ledger.record_outcome(first['cdr_id'], outcome='completed')
        second = self.ledger.request_call(
            policy,
            request_id='req_d2',
            to_e164='+33612345679',
            cli=CLI,
            purpose='contract',
            now=TUESDAY_NOON,
        )
        self.assertEqual(second['reason'], 'daily_quota_exceeded')

    def test_concurrent_same_recipient_denies(self) -> None:
        first = self._allowed_call()
        self.assertEqual(first['decision'], 'allowed')
        second = self.ledger.request_call(
            _policy(),
            request_id='req_concurrent',
            to_e164=TO,
            cli=CLI,
            purpose='contract',
            now=TUESDAY_NOON,
        )
        self.assertEqual(second['reason'], 'already_in_progress')

    def test_un_appel_a_la_fois(self) -> None:
        """Décision Q130 : 10 appels programmés à la même seconde ne partent
        pas ensemble. Avec « Appels en même temps, au plus » à 1, un second
        appel, vers un autre numéro, attend tant que le premier sonne ou se
        tient ; il part quand le premier n'a pas été décroché (90 secondes)
        ou qu'il est fini. Le réglage à 2 en laisse partir deux."""
        from datetime import timedelta

        from serge.voice.bridge import LINE_RETRY, retry_at

        autres = [f'+3361234567{n}' for n in range(1, 5)]
        for numero in (TO, *autres):
            self.ledger.grant_consent(numero, 'contract')

        def demande(ident: str, numero: str, secondes: int) -> dict:
            return self.ledger.request_call(
                _policy(),
                request_id=ident,
                to_e164=numero,
                cli=CLI,
                purpose='contract',
                now=TUESDAY_NOON + timedelta(seconds=secondes),
            )

        self.assertEqual(demande('a1', TO, 0)['decision'], 'allowed')
        # Le premier sonne : la ligne est prise.
        refus = demande('a2', autres[0], 10)
        self.assertEqual(refus['reason'], 'line_busy')
        self.assertEqual(
            retry_at('line_busy')[:16],
            (datetime.now(UTC) + LINE_RETRY).isoformat()[:16],
        )
        # Personne n'a décroché au bout de 90 secondes : le suivant part.
        second = demande('a3', autres[0], 100)
        self.assertEqual(second['decision'], 'allowed')
        # Il est décroché : la ligne reste prise tant qu'il n'est pas fini.
        self.assertIsNotNone(
            self.ledger.claim_outbound(
                autres[0], TUESDAY_NOON + timedelta(seconds=110)
            )
        )
        self.assertEqual(demande('a4', autres[1], 400)['reason'], 'line_busy')
        self.ledger.record_outcome(second['cdr_id'], outcome='completed')
        self.assertEqual(demande('a5', autres[1], 410)['decision'], 'allowed')
        # Le réglage à 2 : un second appel part pendant que celui-ci sonne.
        self._regler('channels.voice.max_concurrent', 2)
        self.assertEqual(demande('a6', autres[2], 420)['decision'], 'allowed')
        self.assertEqual(demande('a7', autres[3], 430)['reason'], 'line_busy')

    def test_un_appel_jamais_referme_ne_bloque_pas_pour_toujours(self) -> None:
        """Le serveur, le 17 novembre 2026 : un appel du 8 octobre resté
        « en cours » (jamais refermé) faisait refuser tout appel vers ce
        numéro. Un appel « en cours » depuis moins d'une heure bloque
        encore ; au-delà, il est fermé (« failed ») et l'appel part."""
        from datetime import timedelta

        vieux = self._allowed_call()
        self.assertEqual(vieux['decision'], 'allowed')

        def demande(numero: str, apres: timedelta) -> dict:
            return self.ledger.request_call(
                _policy(),
                request_id=numero,
                to_e164=TO,
                cli=CLI,
                purpose='contract',
                now=TUESDAY_NOON + apres,
            )

        tot = demande('req_tot', timedelta(minutes=20))
        self.assertEqual(tot['reason'], 'already_in_progress')
        tard = demande('req_tard', timedelta(minutes=100))
        self.assertEqual(tard['decision'], 'allowed')
        issues = {
            c['request_id']: c['outcome']
            for c in self.ledger.calls_for_task('')
        }
        self.assertEqual(issues['req_1'], 'failed')
        self.assertEqual(issues['req_tard'], 'pending')

    def test_debloquer_ferme_tous_les_appels_restes_en_cours(self) -> None:
        """« Débloquer les appels » (Mission Control) : tous les appels
        restés « en cours » sont fermés, même récents ; un appel refusé ou
        déjà terminé ne change pas."""
        # Deux appels à la fois, pour en laisser deux « en cours » (Q130).
        self._regler('channels.voice.max_concurrent', 2)
        fini = self._allowed_call()
        self.ledger.record_outcome(fini['cdr_id'], outcome='completed')
        self._allowed_call(to='+33612345670', request_id='req_2')
        self._allowed_call(to='+33612345671', request_id='req_3')
        self.assertEqual(self.ledger.doctor()['pending'], 2)
        self.assertEqual(self.ledger.close_pending(), 2)
        self.assertEqual(self.ledger.close_pending(), 0)
        self.assertEqual(self.ledger.doctor()['pending'], 0)
        issues = {
            c['request_id']: c['outcome']
            for c in self.ledger.calls_for_task('')
        }
        self.assertEqual(
            issues,
            {'req_1': 'completed', 'req_2': 'failed', 'req_3': 'failed'},
        )
        # Le numéro est de nouveau libre.
        suivant = self._allowed_call(to='+33612345670', request_id='req_4')
        self.assertEqual(suivant['decision'], 'allowed')

    def test_idempotent_replay_and_divergent_replay(self) -> None:
        first = self._allowed_call()
        replay = self.ledger.request_call(
            _policy(),
            request_id='req_1',
            to_e164=TO,
            cli=CLI,
            purpose='contract',
            now=TUESDAY_NOON,
        )
        self.assertTrue(replay['duplicate'])
        self.assertEqual(replay['cdr_id'], first['cdr_id'])
        with self.assertRaises(VoiceBrokerDenied):
            self.ledger.request_call(
                _policy(),
                request_id='req_1',
                to_e164='+33699999999',
                cli=CLI,
                purpose='contract',
                now=TUESDAY_NOON,
            )

    def test_invalid_inputs_deny(self) -> None:
        self.ledger.grant_consent(TO, 'contract')
        bad_number = self.ledger.request_call(
            _policy(),
            request_id='req_badnum',
            to_e164='not-a-number',
            cli=CLI,
            purpose='contract',
            now=TUESDAY_NOON,
        )
        self.assertEqual(bad_number['reason'], 'invalid_recipient_e164')
        bad_purpose = self.ledger.request_call(
            _policy(),
            request_id='req_badpurpose',
            to_e164=TO,
            cli=CLI,
            purpose='spam',
            now=TUESDAY_NOON,
        )
        self.assertEqual(bad_purpose['reason'], 'invalid_purpose')

    def test_claim_outbound_for_agi(self) -> None:
        allowed = self._allowed_call()
        claim = self.ledger.claim_outbound(TO, now=TUESDAY_NOON)
        self.assertIsNotNone(claim)
        assert claim is not None
        self.assertEqual(claim['cdr_id'], allowed['cdr_id'])
        self.assertIsNone(self.ledger.claim_outbound(TO, now=TUESDAY_NOON))

    def test_db_is_owner_only(self) -> None:
        db_path = Path(self.tmp.name) / 'voice.db'
        self.assertEqual(oct(db_path.stat().st_mode & 0o777), '0o600')

    def test_doctor_counts(self) -> None:
        self._allowed_call()
        info = self.ledger.doctor()
        self.assertEqual(info['status'], 'ok')
        self.assertEqual(info['calls'], 1)
        self.assertEqual(info['consents'], 1)

    def test_consentement_visible_des_guards(self) -> None:
        import sqlite3

        from serge.guards import check

        self.ledger.grant_consent(TO, 'contract')
        policy = {
            'consent': {'opt_in_channels': ['voice']},
            'calling_zones': {
                'default': 'FR',
                'FR': {
                    'contact_per_30d': 4,
                    'call_days': ['lun', 'mar', 'mer', 'jeu', 'ven'],
                    'call_windows': [[10, 0, 13, 0], [14, 0, 20, 0]],
                },
            },
        }
        canon = sqlite3.connect(Path(self.tmp.name) / 'canon.db')
        try:
            verdict = check(
                canon,
                policy,
                {
                    'channel': 'voice',
                    'subject': TO,
                    'idempotency_key': 'k-coh',
                },
                TUESDAY_NOON.isoformat(),
            )
        finally:
            canon.close()
        self.assertTrue(verdict.allowed)


if __name__ == '__main__':
    unittest.main()
