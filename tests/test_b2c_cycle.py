#!/usr/bin/env python3
"""L'étape 1 du B2C de bout en bout : chercher des idées pour des
particuliers (décision Q131), avec un faux modèle.

Scénario : un business du B2B est en test, et une idée B2C « Lettres de
réclamation » est déjà candidate. Clem lance un cycle B2C avec son idée
« relire un bail ». « Explorer le web pour des particuliers » cherche
(une seule recherche permise), garde trois pages. « Trier les pages
B2C » les range par paquets de deux : une enrichit l'idée connue, une
montre un besoin nouveau, une est du bruit. « Formuler des idées B2C A »
lit la page en entier et écrit une idée, avec sa fiche (pour qui, les
prix, ce que montre la vidéo, l'usage qui compte) ; « B » n'en écrit
pas. « Choisir les idées B2C » prend l'idée de A et ferme le cycle ;
l'idée choisie attend la validation de Clem dans un ticket (Q141), puis
part en conception (l'étape 2, qui n'est pas jouée ici). L'idée candidate
d'un autre cycle n'est jamais proposée au choix.

Ce qui est vérifié en plus : le B2B n'est ni lu ni touché (ses pages, son
cycle, son business en test), les places B2C se comptent à part, et
arrêter une idée B2C ne réveille aucun déclencheur du B2B. Le ticket de
validation : « Valider », « Choisir un autre » (une autre idée du cycle,
ou un nom introuvable) et « Arrêter le business ». Dans Mission
Control : la fiche d'une idée B2C, et la page Écoute, où Clem suggère son
idée dans le champ de « Lancer un cycle B2C » (dans un vrai navigateur).
"""

from __future__ import annotations

import json
import sqlite3
import sys
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from serge.coupe_circuit import set_heartbeat  # noqa: E402
from serge.db.boot import init_schema  # noqa: E402
from serge.interpreter.queue import process_one  # noqa: E402
from serge.interpreter.triggers import (  # noqa: E402
    fire_button,
    trigger_refusal,
)
from serge.llm.client import ChatResult, ToolCall  # noqa: E402
from serge.mc.actions import ACTES_TICKET  # noqa: E402
from serge.tickets.lifecycle import decide  # noqa: E402
from serge.tickets.reponses import noter_reponse  # noqa: E402
from tests.mc_server_case import McBrowserCase  # noqa: E402

NOW = '2026-11-30T10:00:00+00:00'
PAGE_BAIL = 'https://forum.test/bail-clauses'
PAGE_PUB = 'https://pub.test/promo'
PAGE_RECLAMATION = 'https://forum.test/reclamation-sncf'


def _bloc(texte: str, debut: str) -> Any:
    """Le JSON du bloc dont le titre commence par ``debut``."""
    suite = texte.split(f'## {debut}', 1)[1].split('\n', 1)[1]
    return json.loads(suite.split('\n', 1)[0])


def _appel(nom: str, args: dict) -> ChatResult:
    return ChatResult(
        '', 1, 1, 'faux', 1, (ToolCall('c1', nom, json.dumps(args)),)
    )


def _reponse(data: dict) -> ChatResult:
    return ChatResult(json.dumps(data), 10, 10, 'faux', 1)


class FauxModele:
    """Joue chaque invocation du cycle B2C ; garde ce que chacune a reçu."""

    def __init__(self) -> None:
        self.recu: dict[str, list[dict[str, Any]]] = {}

    def __call__(
        self, _key, _model, messages, tools=None, **_kw
    ) -> ChatResult:
        system, user = messages[0]['content'], messages[1]['content']
        derniers = [m for m in messages if m['role'] == 'tool']
        nom = next(
            n
            for n, marque in (
                ('explorer', 'Tu cherches sur le web des besoins réels de'),
                ('trier', 'Tu tries des pages web gardées par Serge pour'),
                ('formuler', 'Tu formules des idées de produits'),
                ('choisir', 'Tu choisis les idées B2C'),
                ('autre', "qu'il veut tester à la place de celle"),
            )
            if marque in system
        )
        if not derniers:
            self.recu.setdefault(nom, []).append(
                {'system': system, 'user': user, 'outils': tools or []}
            )
        return getattr(self, nom)(user, derniers)

    def explorer(self, _user: str, outils: list) -> ChatResult:
        if not outils:
            return _appel('web_search', {'query': 'relire bail avocat prix'})
        return _reponse(
            {
                'pages': [
                    {'url': PAGE_BAIL, 'titre': 'Bail', 'apercu': 'Mon bail'},
                    {'url': PAGE_PUB, 'titre': 'Promo', 'apercu': 'Achetez'},
                    {
                        'url': PAGE_RECLAMATION,
                        'titre': 'Train en retard',
                        'apercu': 'Comment me faire rembourser ?',
                    },
                ]
            }
        )

    def trier(self, user: str, _outils: list) -> ChatResult:
        pages = _bloc(user, 'Les pages à trier')
        rangement: dict[str, Any] = {
            'enrichit': [],
            'besoin_nouveau': [],
            'bruit': [],
        }
        for page in pages:
            if page['url'] == PAGE_BAIL:
                rangement['besoin_nouveau'].append(page['id'])
            elif page['url'] == PAGE_RECLAMATION:
                rangement['enrichit'].append(
                    {'page': page['id'], 'business': 'v_reclamation'}
                )
            else:
                rangement['bruit'].append(page['id'])
        return _reponse(rangement)

    def formuler(self, user: str, outils: list) -> ChatResult:
        pages = _bloc(user, 'Les pages « besoin nouveau »')
        if len(self.recu['formuler']) == 2:
            return _reponse({'fiches': []})
        if not outils:
            return _appel('lire_page_entiere', {'id': pages[0]['id']})
        return _reponse(
            {
                'fiches': [
                    {
                        'titre': 'Mon bail en clair',
                        'description': 'repère les clauses illégales d’un bail',
                        'pour_qui': 'des locataires qui signent un bail',
                        'prix_habituel': '150 € chez un avocat',
                        'prix_serge': '9 €',
                        'video': 'on colle son bail, les clauses s’allument',
                        'usage': 'une analyse de bail lancée',
                        'observations': 'des locataires demandent sur un forum',
                        'pages': [pages[0]['id']],
                    }
                ]
            }
        )

    def choisir(self, user: str, _outils: list) -> ChatResult:
        candidates = _bloc(user, 'Les idées B2C candidates')
        nouvelle = next(
            c for c in candidates if c['name'] == 'Mon bail en clair'
        )
        return _reponse(
            {'choix': [{'business': nouvelle['id'], 'raison': 'se filme'}]}
        )

    def autre(self, user: str, _outils: list) -> ChatResult:
        texte = _bloc(user, 'Paramètres de la tâche')['texte']
        candidates = _bloc(user, 'Les idées B2C candidates de ce cycle')
        trouvee = [c['id'] for c in candidates if texte in c['name']]
        return _reponse({'idee': trouvee[0] if trouvee else ''})


def _recherche(query: str, limit: int, _web: object, **_cle: object) -> dict:
    return {
        'ok': True,
        'query': query,
        'results': [{'title': 'Bail', 'url': PAGE_BAIL, 'excerpt': '…'}],
    }


PAGES_HTML = {
    PAGE_BAIL: '<title>Bail</title><p>Mon propriétaire a mis une clause'
    ' bizarre dans mon bail.</p><p>Un avocat me demande 150 €.</p>',
}


class CycleB2CTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        init_schema(self.conn)
        set_heartbeat(self.conn, True)
        self.conn.executescript(
            # Un business du B2B en test, et une idée B2C déjà candidate.
            'INSERT INTO ventures(id, name, lifecycle, created_at, updated_at)'
            " VALUES('v_b2b', 'Relances clients', 'SMOKE_RUNNING', 't', 't');"
            'INSERT INTO ventures(id, name, lifecycle, pipeline_id,'
            " created_at, updated_at) VALUES('v_reclamation',"
            " 'Lettres de réclamation', 'B2C_CANDIDATE', 'b2c', 't', 't');"
            'INSERT INTO b2c_ideas(id, venture_id, audience, created_at,'
            " updated_at) VALUES('b2c_i1', 'v_reclamation', 'des voyageurs',"
            " 't', 't');"
            # Les horloges (oublier les vieilles pages…) sont éteintes : on
            # ne regarde que ce que lancent le cycle et les boutons.
            "UPDATE triggers SET enabled=0 WHERE event IN ('every', 'at');"
            # L'étape 2 n'est pas jouée ici : sa conception attend dans une
            # file que le test ne vide pas.
            "UPDATE invocations SET queue_id='voice'"
            " WHERE id='b2c_concevoir_poc';"
            "UPDATE invocation_settings SET value='1'"
            " WHERE invocation_id='b2c_explorer_web'"
            " AND name='recherches_max';"
            "UPDATE invocation_settings SET value='2'"
            " WHERE invocation_id='b2c_trier_pages' AND name='taille_paquet';"
        )
        self.conn.commit()
        for cible, faux in (
            ('serge.listen.web.search_public', _recherche),
            ('serge.listen.page.fetch_html', lambda url, *_: PAGES_HTML[url]),
            ('serge.listen.page.check_host', lambda _url: None),
        ):
            patcher = mock.patch(cible, faux)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.modele = FauxModele()

    def _vider(self) -> None:
        """Joue l'étape 1 et ses tickets. L'étape 2 (concevoir le petit
        produit) n'est pas jouée ici : sa tâche attend."""
        for _ in range(60):
            fait = [
                process_one(self.conn, file, now=NOW, caller=self.modele)
                for file in ('works', 'conversations')
            ]
            if not any(fait):
                break
        echecs = self.conn.execute(
            "SELECT invocation_id, last_error FROM tasks WHERE status='failed'"
        ).fetchall()
        self.assertEqual(echecs, [])

    def _ticket(self) -> tuple[str, dict[str, str]]:
        """Le dernier ticket « Idée B2C à valider », et son contenu."""
        row = self.conn.execute(
            "SELECT id, payload_json FROM tickets WHERE type='B2C_IDEE'"
            ' ORDER BY rowid DESC'
        ).fetchone()
        self.assertIsNotNone(row)
        return str(row[0]), json.loads(row[1])

    def _concevoir(self) -> list[tuple]:
        """Les paramètres de la conception qui attend, s'il y en a une."""
        return self.conn.execute(
            'SELECT p.name, p.value FROM tasks t JOIN task_params p'
            " ON p.task_id=t.id WHERE t.invocation_id='b2c_concevoir_poc'"
            " AND t.status='ready' ORDER BY 1"
        ).fetchall()

    def _repondre(self, acte: str, texte: str = '') -> str:
        """Clem répond au ticket de validation, comme dans Mission
        Control ; rend le ticket."""
        ticket = self._ticket()[0]
        decide(
            self.conn, ticket, ACTES_TICKET[acte], actor='owner', note=texte
        )
        noter_reponse(self.conn, ticket, acte, texte, 'owner')
        self.conn.commit()
        self._vider()
        return ticket

    def _lifecycles(self) -> dict[str, str]:
        return dict(
            self.conn.execute(
                "SELECT name, lifecycle FROM ventures WHERE pipeline_id='b2c'"
            ).fetchall()
        )

    def _cycle(self) -> None:
        self.assertIsNotNone(
            fire_button(
                self.conn,
                'b2c_lancer_cycle',
                {
                    'ton idée, facultative : un service que des particuliers'
                    ' paient trop cher': 'relire un bail'
                },
            )
        )
        self._vider()

    def test_le_cycle_b2c_complet(self) -> None:
        self._cycle()
        self.assertEqual(
            dict(self.conn.execute('SELECT url, label FROM b2c_pages')),
            {
                PAGE_BAIL: 'preuve',
                PAGE_PUB: 'bruit',
                PAGE_RECLAMATION: 'enrichit',
            },
        )
        idee = self.conn.execute(
            'SELECT id, name, pipeline_id, lifecycle, choice_reason,'
            " observations FROM ventures WHERE name='Mon bail en clair'"
        ).fetchone()
        self.assertEqual(
            idee[1:],
            (
                'Mon bail en clair',
                'b2c',
                'B2C_SELECTED',
                'se filme',
                'des locataires demandent sur un forum',
            ),
        )
        self.assertEqual(
            self.conn.execute(
                'SELECT audience, usual_price, serge_price, video_pitch,'
                ' usage_action FROM b2c_ideas WHERE venture_id=?',
                (idee[0],),
            ).fetchone(),
            (
                'des locataires qui signent un bail',
                '150 € chez un avocat',
                '9 €',
                'on colle son bail, les clauses s’allument',
                'une analyse de bail lancée',
            ),
        )
        preuves = self.conn.execute(
            'SELECT s.venture_id, p.url FROM b2c_idea_sources s'
            ' JOIN b2c_pages p ON p.id=s.page_id ORDER BY p.url'
        ).fetchall()
        self.assertEqual(
            preuves,
            [(idee[0], PAGE_BAIL), ('v_reclamation', PAGE_RECLAMATION)],
        )
        self.assertEqual(
            self.conn.execute(
                'SELECT status, guide, finished_at<>"" FROM b2c_cycles'
            ).fetchone(),
            ('CLOSED', 'relire un bail', 1),
        )
        # L'idée choisie attend la validation de Clem dans un ticket : rien
        # ne part en conception avant (Q141).
        self.assertEqual(self._concevoir(), [])
        ticket, contenu = self._ticket()
        self.assertEqual(
            self.conn.execute(
                'SELECT venture_id, ref_table FROM tickets WHERE id=?',
                (ticket,),
            ).fetchone(),
            (idee[0], 'b2c_ideas'),
        )
        self.assertIn('Mon bail en clair', contenu['Le business'])
        self.assertIn('150 € chez un avocat', contenu["L'idée"])
        self.assertIn(PAGE_BAIL, contenu['Les preuves'])
        self.assertIn('relire un bail', contenu["L'idée suggérée"])
        # La candidate d'un autre cycle n'est pas une autre idée du cycle.
        self.assertNotIn(
            'Lettres de réclamation', contenu['Les autres idées du cycle']
        )
        # Clem valide : l'idée part en conception (étape 2), au tour 1.
        self._repondre('valider')
        self.assertEqual(
            self._concevoir(), [('tour', '1'), ('venture_id', idee[0])]
        )
        self.assertEqual(
            self._lifecycles()['Mon bail en clair'], 'B2C_SELECTED'
        )
        # Le B2B n'est pas touché : ni pages, ni cycle, ni son business.
        for table in ('listen_docs', 'listen_cycles', 'venture_sources'):
            self.assertEqual(
                self.conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone(),
                (0,),
                table,
            )
        self.assertEqual(
            self.conn.execute(
                "SELECT lifecycle FROM ventures WHERE id='v_b2b'"
            ).fetchone(),
            ('SMOKE_RUNNING',),
        )

    def test_la_fiche_d_une_idee_b2c(self) -> None:
        """Mission Control : une fiche à elle, avec le pipeline, la fiche
        d'idée et les preuves, et le bouton du B2C. Un bouton qui n'est
        d'aucune étape (« Supprimer de Stripe ») sert aux deux pipelines."""
        from serge.mc.proj_objet import project_objet

        self._cycle()
        ident = self.conn.execute(
            "SELECT id FROM ventures WHERE name='Mon bail en clair'"
        ).fetchone()[0]
        fiche = project_objet(self.conn, 'venture', ident)
        champs = {c['k']: c['v'] for c in fiche['champs']}
        self.assertEqual(champs['Pipeline'], 'B2C')
        self.assertEqual(
            champs['Où on en est'], 'Idée B2C choisie pour un test'
        )
        self.assertEqual(champs['Prix de Serge'], '9 €')
        self.assertEqual(
            fiche['cadres'][0]['champs'], [{'k': 'Bail', 'v': PAGE_BAIL}]
        )
        self.assertIn(
            'Arrêter cette idée B2C', [a['libelle'] for a in fiche['actions']]
        )
        # La fiche d'un business du B2B dit son pipeline, et n'a pas ce bouton.
        b2b = project_objet(self.conn, 'venture', 'v_b2b')
        self.assertEqual(
            {c['k']: c['v'] for c in b2b['champs']}['Pipeline'], 'B2B'
        )
        self.assertNotIn(
            'Arrêter cette idée B2C', [a['libelle'] for a in b2b['actions']]
        )

    def test_la_page_ecoute_a_son_bloc_b2c(self) -> None:
        from serge.mc.proj_ecoute import project_ecoute

        self._cycle()
        ecoute = project_ecoute(self.conn, {}, NOW)
        b2c = ecoute['b2c']
        lancer = next(
            b for b in b2c['boutons'] if b['id'] == 'b2c_lancer_cycle'
        )
        self.assertEqual(
            lancer['champs'],
            [
                'ton idée, facultative : un service que des particuliers'
                ' paient trop cher'
            ],
        )
        self.assertEqual(
            [
                (c['texte'], c['occupe'], c['max'])
                for c in lancer['conditions']
            ],
            [
                ('Cycle de recherche B2C en cours', 0, 1),
                ('Places de test B2C occupées', 1, 2),
            ],
        )
        self.assertEqual(b2c['cycle']['guide'], 'relire un bail')
        self.assertEqual(
            sorted((c['title'], c['status']) for c in b2c['candidates']),
            [
                ('Lettres de réclamation', 'B2C_CANDIDATE'),
                ('Mon bail en clair', 'B2C_SELECTED'),
            ],
        )
        # Le bloc du B2B ne montre rien du B2C.
        self.assertIsNone(ecoute['cycle'])
        self.assertEqual(ecoute['candidates'], [])

    def test_ce_que_recoit_chaque_invocation(self) -> None:
        self._cycle()
        recu = self.modele.recu
        explorer = recu['explorer'][0]
        # Sa place est dans la chaîne du B2C, pas dans celle du B2B.
        self.assertIn(
            'La chaîne : 1. Idées pour particuliers → 2. Petit produit'
            ' gratuit',
            explorer['system'],
        )
        self.assertIn(
            'dans l’étape 1 « Idées pour particuliers »', explorer['system']
        )
        # Il voit les idées du B2C, jamais les business du B2B.
        courte = explorer['user'].split('Les business (version courte')[1]
        self.assertIn('Lettres de réclamation', courte)
        self.assertNotIn('Relances clients', explorer['user'])
        # Trois pages, deux par paquet : deux appels à « Trier ».
        self.assertEqual(len(recu['trier']), 2)
        # B voit l'idée de A, et plus la page que A a utilisée.
        a, b = recu['formuler']
        self.assertEqual(
            len(_bloc(a['user'], 'Les pages « besoin nouveau »')), 1
        )
        self.assertEqual(_bloc(b['user'], 'Les pages « besoin nouveau »'), [])
        self.assertIn('Mon bail en clair', b['user'])
        choisir = recu['choisir'][0]
        self.assertIn('Serge a\n2 places de test B2C', choisir['system'])
        # Le choix ne voit que les candidates de son cycle : jamais celle
        # d'un cycle d'avant (Q141).
        candidates = _bloc(choisir['user'], 'Les idées B2C candidates')
        self.assertEqual(
            [c['name'] for c in candidates], ['Mon bail en clair']
        )
        # A, B et le choix lisent l'idée que Clem a suggérée (Q141).
        for invocation in (a, b, choisir):
            cycle = _bloc(
                invocation['user'], 'Le cycle en cours et son texte de guidage'
            )
            self.assertEqual(cycle[0]['guide'], 'relire un bail')

    def test_clem_choisit_une_autre_idee_du_cycle(self) -> None:
        """« Choisir un autre » : l'idée écrite, du même cycle, part en
        conception ; celle de Serge redevient candidate."""
        self._cycle()
        cycle = self.conn.execute('SELECT id FROM b2c_cycles').fetchone()[0]
        # B avait écrit une seconde idée dans le même cycle.
        self.conn.executescript(
            'INSERT INTO ventures(id, name, lifecycle, pipeline_id,'
            " created_at, updated_at) VALUES('v_dossier',"
            " 'Mon dossier de location', 'B2C_CANDIDATE', 'b2c', 't', 't');"
            'INSERT INTO b2c_ideas(id, venture_id, cycle_id, audience,'
            " created_at, updated_at) VALUES('b2c_i2', 'v_dossier',"
            f" '{cycle}', 'des locataires', 't', 't');"
        )
        self._repondre('choisir_autre', 'dossier de location')
        self.assertEqual(
            self._lifecycles(),
            {
                'Lettres de réclamation': 'B2C_CANDIDATE',
                'Mon bail en clair': 'B2C_CANDIDATE',
                'Mon dossier de location': 'B2C_SELECTED',
            },
        )
        self.assertEqual(
            self._concevoir(), [('tour', '1'), ('venture_id', 'v_dossier')]
        )
        # Le lecteur n'a vu que les candidates de ce cycle.
        vues = _bloc(
            self.modele.recu['autre'][0]['user'],
            'Les idées B2C candidates de ce cycle',
        )
        self.assertEqual(
            [c['name'] for c in vues], ['Mon dossier de location']
        )

    def test_un_nom_introuvable_rouvre_le_ticket(self) -> None:
        """Un nom qui ne correspond à aucune idée du cycle : Clem est
        prévenu, et le ticket de validation de l'idée de Serge revient."""
        self._cycle()
        premier = self._repondre('choisir_autre', 'Lettres de réclamation')
        self.assertEqual(self._concevoir(), [])
        self.assertEqual(
            self._lifecycles()['Mon bail en clair'], 'B2C_SELECTED'
        )
        self.assertNotEqual(self._ticket()[0], premier)
        self.assertIn(
            'Aucune idée B2C du cycle ne correspond au nom écrit',
            [
                str(r[0])
                for r in self.conn.execute(
                    "SELECT title FROM tickets WHERE type<>'B2C_IDEE'"
                )
            ],
        )

    def test_clem_arrete_l_idee_choisie(self) -> None:
        """« Arrêter le business » : l'idée s'arrête et libère sa place ; un
        cycle repart (son exploration attend ici)."""
        self._cycle()
        self.conn.execute(
            "UPDATE invocations SET enabled=0 WHERE id='b2c_explorer_web'"
        )
        self._repondre('arreter_business')
        self.assertEqual(
            self._lifecycles()['Mon bail en clair'], 'B2C_STOPPED'
        )
        self.assertEqual(self._concevoir(), [])
        self.assertEqual(
            self.conn.execute(
                "SELECT COUNT(*) FROM b2c_cycles WHERE status='OPEN'"
            ).fetchone(),
            (1,),
        )

    def test_les_places_b2c_se_comptent_a_part(self) -> None:
        self.assertEqual(trigger_refusal(self.conn, 'b2c_lancer_cycle'), '')
        self.conn.executescript(
            'INSERT INTO ventures(id, name, lifecycle, pipeline_id,'
            " created_at, updated_at) VALUES('v1', 'a', 'B2C_SELECTED',"
            " 'b2c', 't', 't'), ('v2', 'b', 'B2C_SELECTED', 'b2c', 't', 't');"
        )
        self.assertEqual(
            trigger_refusal(self.conn, 'b2c_lancer_cycle'),
            'Places de test B2C occupées : 2 sur 2',
        )
        # Le cycle du B2B, lui, a toujours ses places.
        self.assertEqual(trigger_refusal(self.conn, 'lancer_cycle'), '')

    def test_arreter_une_idee_ne_reveille_pas_le_b2b(self) -> None:
        """Arrêter une idée B2C relance un cycle de recherche du B2C (son
        exploration attend ici), jamais celui du B2B."""
        self.conn.execute(
            "UPDATE invocations SET enabled=0 WHERE id='b2c_explorer_web'"
        )
        fire_button(
            self.conn,
            'b2c_bouton_arreter_idee',
            {'venture_id': 'v_reclamation'},
        )
        # Le même bouton, sur un business du B2B, ne change rien.
        fire_button(
            self.conn, 'b2c_bouton_arreter_idee', {'venture_id': 'v_b2b'}
        )
        self._vider()
        self.assertEqual(
            dict(self.conn.execute('SELECT id, lifecycle FROM ventures')),
            {'v_b2b': 'SMOKE_RUNNING', 'v_reclamation': 'B2C_STOPPED'},
        )
        self.assertEqual(
            [
                r[0]
                for r in self.conn.execute(
                    'SELECT DISTINCT invocation_id FROM tasks ORDER BY 1'
                )
            ],
            ['b2c_arreter_idee', 'b2c_ouvrir_cycle'],
        )


class EcouteB2CDansLeNavigateurTests(McBrowserCase):
    """Clem suggère une idée au B2C depuis la page Écoute."""

    def _base(self, sql: str) -> list[tuple]:
        conn = sqlite3.connect(self.db_path)
        try:
            return conn.execute(sql).fetchall()
        finally:
            conn.close()

    def test_suggerer_une_idee_b2c(self) -> None:
        from playwright.sync_api import expect

        page = self._auth_context().new_page()
        self._watch_errors(page)
        page.goto(f'{self.base}/owner#/ecoute')
        bloc = page.locator('[data-ecoute="b2c-boutons"]')
        expect(bloc).to_contain_text(
            'Places de test B2C occupées : 0 sur 2.', timeout=10000
        )
        bloc.locator('textarea').first.fill('relire un bail')
        bloc.locator('[data-trigger="b2c_lancer_cycle"]').click()
        sql = (
            'SELECT p.value FROM tasks t JOIN task_params p ON p.task_id=t.id'
            " WHERE t.invocation_id='b2c_ouvrir_cycle' AND p.name='guide'"
        )
        fin = time.monotonic() + 10
        while not self._base(sql) and time.monotonic() < fin:
            time.sleep(0.2)
        self.assertEqual(self._base(sql), [('relire un bail',)])
        # Le bouton du B2B, lui, n'a rien lancé.
        self.assertEqual(
            self._base(
                "SELECT COUNT(*) FROM tasks WHERE invocation_id='ouvrir_cycle'"
            ),
            [(0,)],
        )


if __name__ == '__main__':
    unittest.main()
