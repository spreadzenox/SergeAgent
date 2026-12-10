#!/usr/bin/env python3
"""MC front E2E navigateur (skip gracieux si Chromium indisponible)."""

from __future__ import annotations

import sys
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from serge.funnels.contacts import add_address  # noqa: E402
from tests.mc_server_case import McBrowserCase  # noqa: E402
from tests.taches_fixtures import (  # noqa: E402
    invocations,
    sans_pipeline_de_depart,
    tache,
)


class McFrontTests(McBrowserCase):
    def test_se_connecter_par_le_formulaire(self) -> None:
        """Le vrai chemin d'un propriétaire : la page de connexion, le
        jeton tapé, « Se connecter ». Les pages de Mission Control
        interdisent le référent, et le navigateur envoie alors une origine
        vide en validant le formulaire : la connexion passe quand même, et
        un clic dans la console agit ensuite."""
        ctx = self._browser.new_context()
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        origines: list[str | None] = []
        page.on(
            'request',
            lambda r: (
                origines.append(r.all_headers().get('origin'))
                if r.method == 'POST' and r.url.endswith('/owner/login')
                else None
            ),
        )
        page.goto(f'{self.base}/owner/login')
        page.fill('#token', 'un-mauvais-jeton')
        page.click('button[type=submit]')
        page.wait_for_load_state('domcontentloaded')
        self.assertTrue(page.is_visible('[data-error="auth"]'))
        page.fill('#token', self.TOKEN)
        page.click('button[type=submit]')
        page.wait_for_url(f'{self.base}/owner')
        self.assertIn('mission control', page.inner_text('h1').lower())
        # Le navigateur a bien validé le formulaire avec une origine vide.
        self.assertEqual(origines, ['null', 'null'])
        # Une action de la console part bien avec la session du formulaire.
        statut = page.evaluate(
            """async () => (await fetch('/owner/api/coupe', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: '{}',
            })).status"""
        )
        self.assertNotIn(statut, (401, 403))

    def test_page_live_etats_vides(self) -> None:
        from playwright.sync_api import expect

        page = self._auth_context().new_page()
        self._watch_errors(page)
        page.goto(f'{self.base}/owner')
        for text in (
            'Serge est arrêté',
            'Aucun urgent',
            'File vide',
            'Aucune activité',
            'Ce que Serge coûte ce mois-ci',
        ):
            expect(page.locator('#page')).to_contain_text(text)

    def test_snapshot_sans_stream(self) -> None:
        page = self._auth_context().new_page()
        self._watch_errors(page)
        page.goto(f'{self.base}/owner?snapshot=1')
        self._wait_for(
            page, "window.__MC && window.__MC.stats.mode === 'snapshot'"
        )
        page.get_by_text('File vide').wait_for(timeout=10000)

    def test_tick_identique_skippe(self) -> None:
        page = self._auth_context().new_page()
        self._watch_errors(page)
        page.goto(f'{self.base}/owner')
        self._wait_for(page, 'window.__MC && window.__MC.stats.applied >= 1')
        self._wait_for(page, 'window.__MC && window.__MC.stats.skipped >= 1')

    def test_sidebar_navigation(self) -> None:
        import sqlite3

        conn = sqlite3.connect(self.db_path)
        sans_pipeline_de_depart(conn)
        conn.commit()
        conn.close()
        page = self._auth_context().new_page()
        self._watch_errors(page)
        page.goto(f'{self.base}/owner')
        links = page.locator('.barre-laterale nav a')
        self.assertEqual(links.count(), 12)
        self.assertEqual(links.nth(11).text_content().strip(), 'Système')
        self.assertEqual(links.nth(1).text_content().strip(), 'Carte')
        links.nth(1).click()
        page.get_by_text('Aucune invocation en base').wait_for(timeout=10000)
        self.assertEqual(page.evaluate('window.__MC.stats.page'), 'p2')
        active = page.locator('.barre-laterale a.actif')
        self.assertEqual(active.count(), 1)
        self.assertEqual(active.first.text_content().strip(), 'Carte')
        links.nth(2).click()
        page.locator('[data-section="tickets"]').wait_for(timeout=10000)
        self.assertEqual(page.evaluate('window.__MC.stats.page'), 'p3')
        links.nth(3).click()
        page.locator('.memory-tabs').wait_for(timeout=10000)
        self.assertEqual(page.evaluate('window.__MC.stats.page'), 'p4')
        links.nth(4).click()
        page.locator('[data-section="politique_active"]').wait_for(
            timeout=10000
        )
        self.assertEqual(page.evaluate('window.__MC.stats.page'), 'p5')
        links.nth(5).click()
        page.locator('[data-section="entonnoir"]').wait_for(timeout=10000)
        self.assertEqual(page.evaluate('window.__MC.stats.page'), 'p6')
        links.nth(6).click()
        page.locator('[data-section="bridge_statut"]').wait_for(timeout=10000)
        self.assertEqual(page.evaluate('window.__MC.stats.page'), 'p7')
        links.nth(7).click()
        page.locator('[data-section="charte_metriques"]').wait_for(
            timeout=10000
        )
        self.assertEqual(page.evaluate('window.__MC.stats.page'), 'p8')
        links.nth(8).click()
        page.locator('[data-section="identite"]').wait_for(timeout=10000)
        self.assertEqual(page.evaluate('window.__MC.stats.page'), 'p9')
        links.nth(0).click()
        page.get_by_text('File vide').wait_for(timeout=5000)
        self.assertEqual(page.evaluate('window.__MC.stats.page'), 'p0')

    def test_hash_inconnu_retombe_live(self) -> None:
        page = self._auth_context().new_page()
        self._watch_errors(page)
        page.goto(f'{self.base}/owner#/nope')
        page.get_by_text('File vide').wait_for(timeout=5000)
        self.assertEqual(page.evaluate('location.hash'), '#/live')

    def test_page_live_donnees(self) -> None:
        import sqlite3

        from playwright.sync_api import expect

        now = datetime.now(UTC)
        iso = now.isoformat()
        soon = (now + timedelta(minutes=5)).isoformat()
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute(
                'INSERT INTO contacts(id, venture_id, display, created_at, updated_at) VALUES(?,?,?,?,?)',
                (
                    'p1',
                    'v1',
                    'Ada',
                    iso,
                    iso,
                ),
            )
            add_address(conn, 'p1', 'email', 'ada@x.io')
            invocations(
                conn, ('envoyer', 'Envoyer un e-mail', 'prospection_light')
            )
            tache(
                conn,
                'envoyer',
                {'venture_id': 'v1'},
                key='k1',
                status='running',
            )
            conn.execute(
                'INSERT INTO tickets(id, type, title, state, expiry_at,'
                " created_at, updated_at) VALUES('t1','GUICHET','Captcha',"
                "'OPEN',?,?,?)",
                (soon, iso, iso),
            )
            conn.execute(
                'INSERT INTO touches(id, campaign_id, contact_id, channel,'
                ' status, idempotency_key, created_at, updated_at)'
                " VALUES('t1','c1','p1','email','sent','k-t1',?,?)",
                (iso, iso),
            )
            conn.execute(
                'INSERT INTO llm_usage(point, tier, model, tokens_in,'
                ' tokens_out, latency_ms, verdict, created_at)'
                " VALUES('classify','T1','m',2000,1000,10,'ok',?)",
                (iso,),
            )
            conn.commit()
        finally:
            conn.close()
        page = self._auth_context().new_page()
        self._watch_errors(page)
        page.goto(f'{self.base}/owner')
        for text in (
            'Envoyer un e-mail',
            'Captcha',
            'Guichet',
            'Ada',
            '3000 jetons',
        ):
            expect(page.locator('#page')).to_contain_text(text)

    def test_drawer_trace_au_clic(self) -> None:
        import sqlite3

        from playwright.sync_api import expect

        conn = sqlite3.connect(self.db_path)
        try:
            invocations(
                conn, ('envoyer', 'Envoyer un e-mail', 'prospection_light')
            )
            tache(
                conn,
                'envoyer',
                {'venture_id': 'v1', 'note': 'Appel propre.'},
                key='k9',
                status='running',
                created_at='2026-09-10T10:00:00+00:00',
            )
            conn.commit()
        finally:
            conn.close()
        page = self._auth_context().new_page()
        self._watch_errors(page)
        page.goto(f'{self.base}/owner')
        page.locator('[data-section="file"] .clic-ligne').first.click()
        page.get_by_text('Preuve — jusqu’au dernier caractère').wait_for(
            timeout=10000
        )
        expect(page.locator('#page')).to_contain_text('Envoyer un e-mail')
        expect(page.locator('#page')).to_contain_text('Appel propre.')

    def test_l_activite_mene_a_ce_qu_une_tache_a_rendu(self) -> None:
        """« Tâche terminée — Fouiller un réseau » ouvre la fiche de la
        tâche, où sa réponse se lit champ par champ ; « Toutes les tâches
        finies » ouvre l'historique, qui y mène aussi."""
        import json
        import sqlite3

        from playwright.sync_api import expect

        from serge.db.store import append_event

        conn = sqlite3.connect(self.db_path)
        try:
            invocations(
                conn, ('fouiller', 'Fouiller un réseau', 'prospection_light')
            )
            ident = tache(
                conn, 'fouiller', {'mission': 'avis'}, key='kf', status='done'
            )
            conn.execute(
                'UPDATE tasks SET answer_json=? WHERE id=?',
                (
                    json.dumps(
                        {
                            'resume': 'Deux avis opposés.',
                            'trouvailles': [
                                {
                                    'url': 'https://site.example/fil',
                                    'titre': 'Un fil',
                                }
                            ],
                        }
                    ),
                    ident,
                ),
            )
            append_event(
                conn,
                actor='invocation:fouiller',
                type='tool.call',
                payload={'task': ident, 'tool': 'agir', 'ok': True},
            )
            append_event(
                conn,
                actor='invocation:fouiller',
                type='task.done',
                payload={'task': ident, 'rows_written': 0},
            )
            conn.commit()
        finally:
            conn.close()
        page = self._auth_context().new_page()
        self._watch_errors(page)
        page.goto(f'{self.base}/owner')
        activite = page.locator('[data-section="feed"]')
        ligne = activite.locator('.clic-ligne')
        expect(ligne).to_have_count(1)
        expect(ligne).to_contain_text('Tâche terminée — Fouiller un réseau')
        ligne.click()
        fiche = page.locator('.fiche-objet')
        expect(fiche).to_contain_text('Deux avis opposés.')
        expect(fiche).to_contain_text('Trouvailles (1)')
        expect(fiche.locator('.groupe-fiche a')).to_have_attribute(
            'href', 'https://site.example/fil'
        )
        expect(fiche.locator('.journal')).to_have_count(2)
        # Une date de la base s'écrit à l'heure d'ici, sans son « T ».
        finie = fiche.locator('dt', has_text='Finie').locator('+ dd')
        expect(finie).not_to_contain_text('T')
        page.goto(f'{self.base}/owner')
        page.get_by_role('button', name='Toutes les tâches finies').click()
        rang = page.locator('table.matrice tbody tr')
        expect(rang).to_have_count(1)
        expect(rang).to_contain_text('Fouiller un réseau')
        expect(rang).to_contain_text('Deux avis opposés.')
        rang.click()
        expect(page.locator('.fiche-objet')).to_contain_text('Trouvailles (1)')

    def test_une_tache_echouee_se_relance_depuis_en_direct(self) -> None:
        """Décision Q142 : « Échouées à relancer : 1 » sous la file ouvre la
        liste ; « Relancer » fait repartir la tâche, et la ligne s'en va."""
        import sqlite3

        from playwright.sync_api import expect

        from serge.interpreter.run import fail_task

        conn = sqlite3.connect(self.db_path)
        try:
            invocations(
                conn,
                ('construire', 'Construire le produit', 'prospection_light'),
            )
            ident = tache(conn, 'construire', {'n': '1'}, key='ke')
            fail_task(conn, ident, 'ReadError: Connection reset by peer')
            conn.commit()
        finally:
            conn.close()
        page = self._auth_context().new_page()
        self._watch_errors(page)
        page.goto(f'{self.base}/owner')
        bouton = page.get_by_role('button', name='Échouées à relancer : 1')
        expect(bouton).to_be_visible()
        bouton.click()
        fiche = page.locator('.fiche-objet')
        expect(fiche).to_contain_text('Construire le produit')
        expect(fiche).to_contain_text('Connection reset by peer')
        fiche.get_by_role('button', name='Relancer').click()
        page.locator('.modale').get_by_role('button', name='Relancer').click()
        expect(fiche).to_contain_text('Aucune tâche échouée.')
        conn = sqlite3.connect(self.db_path)
        try:
            relancee = conn.execute(
                'SELECT status FROM tasks WHERE origin_ref=?',
                (f'reparti:{ident}',),
            ).fetchall()
        finally:
            conn.close()
        self.assertEqual(relancee, [('ready',)])
        page.goto(f'{self.base}/owner')
        expect(page.locator('#file-echouees')).to_be_hidden()

    def test_composants_hud(self) -> None:
        page = self._auth_context().new_page()
        self._watch_errors(page)
        page.goto(f'{self.base}/owner')
        result = page.evaluate("""(async () => {
          const ui = await import('/static/mc/components.js');
          const out = {};
          const shown = ui.toast(document.body, 'Enregistré', 'succes');
          out.toast = shown.className;
          const gauge = ui.createGauge();
          document.body.append(gauge);
          ui.updateGauge(gauge, 0.5, 'alerte');
          out.gauge = gauge.querySelector('span').style.width;
          out.gaugeLevel = gauge.className;
          const spark = ui.sparkline([1, 2, 3]);
          out.spark = spark.tagName.toLowerCase() + ':'
            + spark.querySelector('polyline').getAttribute('points')
              .split(' ').length;
          const done = ui.confirmModal(document.body, {
            title: 'T', message: 'M',
          });
          document.querySelector('.fond-modale button').click();
          out.modal = await done;
          const close = ui.openDrawer(
            document.body, 'Détails', document.createElement('div')
          );
          await new Promise((r) => requestAnimationFrame(() => r()));
          out.drawer = !!document.querySelector('.drawer.ouvert');
          close();
          out.drawerClosed = !document.body.contains(
            document.querySelector('.drawer')
          );
          return out;
        })()""")
        self.assertEqual(result['toast'], 'toast toast-succes')
        self.assertEqual(result['gauge'], '50%')
        self.assertIn('alerte', result['gaugeLevel'])
        self.assertEqual(result['spark'], 'svg:3')
        self.assertTrue(result['modal'])
        self.assertTrue(result['drawer'])
        self.assertTrue(result['drawerClosed'])


if __name__ == '__main__':
    unittest.main()
