#!/usr/bin/env python3
"""Les capacités du chantier : le bac à sable où l'on code un produit.

Un chantier est un conteneur Docker, un par business et par livrable,
gardé entre deux tâches. Les paramètres ``venture_id``, ``deliverable``
et ``profile`` sont figés en base sur l'outil : le modèle ne choisit
jamais dans quel chantier il travaille.
"""

from __future__ import annotations

from serge.capabilities.model import Capability, Param

_OU = (
    Param('venture_id', 'text', True, 'Le business du chantier.'),
    Param('deliverable', 'text', True, 'Le livrable : poc, produit…'),
    Param('profile', 'text', True, 'Le profil du bac à sable (Policy).'),
    Param(
        'env_secrets',
        'text',
        False,
        'Les secrets du conteneur, à sa création, figés en base :'
        ' STRIPE_SECRET_KEY=stripe-test.key.',
        frozen=True,
    ),
)

CHANTIER: tuple[Capability, ...] = (
    Capability(
        'sandbox_command',
        'Lancer une commande dans le chantier',
        'Lance une commande shell dans le chantier du business (dossier'
        ' /work) et rend sa sortie et son code de retour, coupés à la taille'
        ' maximale d’un résultat d’outil. En arrière-plan (un serveur de'
        ' développement), elle rend la main tout de suite et sa sortie va'
        ' dans un fichier. Allumer un chantier éteint les autres : un seul'
        ' tourne à la fois. Un chantier qui dépasse son disque permis est'
        ' arrêté.',
        'serge/sandbox/chantier.py',
        (
            *_OU,
            Param('command', 'text', True, 'La commande, lancée par sh.'),
            Param(
                'background',
                'bool',
                False,
                'Vrai pour la laisser tourner (un serveur).',
            ),
            Param(
                'dir',
                'text',
                False,
                'Le dossier d’où elle part, relatif à /work (sinon /work).',
            ),
        ),
    ),
    Capability(
        'sandbox_text_editor',
        'Voir et modifier les fichiers du chantier',
        'Voit un fichier du chantier (ses lignes numérotées) ou un dossier'
        ' (ses fichiers), crée un fichier, remplace un passage exact présent'
        ' une seule fois, ou insère du texte après une ligne. Les mêmes'
        ' paramètres que l’éditeur de texte d’Anthropic.',
        'serge/sandbox/fichiers.py',
        (
            *_OU,
            Param(
                'command',
                'text',
                True,
                'view (voir), create (créer ou remplacer un fichier entier),'
                ' str_replace (remplacer un passage), insert (insérer).',
            ),
            Param('path', 'text', True, 'Le fichier ou le dossier (/work/…).'),
            Param(
                'view_range',
                'list',
                False,
                'view : la première et la dernière ligne ([1, 80] ; -1 :'
                ' jusqu’à la fin).',
            ),
            Param('file_text', 'text', False, 'create : tout le fichier.'),
            Param(
                'old_str',
                'text',
                False,
                'str_replace : le passage exact, présent une seule fois.',
            ),
            Param(
                'new_str', 'text', False, 'str_replace : le nouveau passage.'
            ),
            Param(
                'insert_line',
                'number',
                False,
                'insert : la ligne après laquelle insérer (0 : au début).',
            ),
            Param(
                'insert_text', 'text', False, 'insert : le texte à insérer.'
            ),
            Param(
                'lecture_seule',
                'text',
                False,
                'oui : seulement voir (un relecteur ne modifie rien).',
                frozen=True,
            ),
        ),
        anthropic='text_editor_20250728',
    ),
)
