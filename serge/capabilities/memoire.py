#!/usr/bin/env python3
"""Les capacités des notes et des leçons (décision Q140) : prendre une
note à chaud, relire un épisode et le clore, proposer une leçon à des
invocations, lire les leçons, et ce que fait « Garder »."""

from __future__ import annotations

from serge.capabilities.model import Capability, Param

_EPISODE = Param(
    'episode_id',
    'text',
    False,
    'L’épisode (vide : toutes les notes ouvertes du business).',
)
_BUSINESS = Param('venture_id', 'text', False, 'Le business (vide : tous).')

MEMOIRE: tuple[Capability, ...] = (
    Capability(
        'take_note',
        'Prendre une note',
        'Note à chaud, pendant le travail, ce qui servira la prochaine fois :'
        ' ce qui a fait galérer ou perdre du temps, une astuce qui a marché,'
        ' un piège. Personne ne la valide. Elle va à l’épisode de'
        ' l’invocation ; l’invocation la relit aux passages suivants, et à'
        ' la fin de l’épisode Serge en tire des leçons, avec du recul.',
        'serge/memory/notes.py',
        (
            Param(
                'note',
                'text',
                True,
                'La note, avec le détail utile : ce qui s’est passé, ce qui'
                ' a marché ou pas, pourquoi.',
            ),
        ),
    ),
    Capability(
        'read_episode',
        'Lire un épisode',
        'Un épisode et ses notes encore ouvertes : son titre, ses'
        ' invocations, leur rôle et combien de fois chacune a travaillé,'
        ' puis les notes dans l’ordre où elles ont été prises.',
        'serge/memory/notes.py',
        (_EPISODE, _BUSINESS),
    ),
    Capability(
        'close_episode',
        'Clore les notes d’un épisode',
        'Marque comme relues les notes d’un épisode prises avant que la'
        ' tâche qui en a tiré les leçons ne commence. Sans LLM.',
        'serge/memory/notes.py',
        (_EPISODE, _BUSINESS),
    ),
    Capability(
        'propose_lesson',
        'Proposer une leçon',
        'Propose une leçon à une ou plusieurs invocations, en remplaçant'
        ' au besoin des leçons déjà là. Son ticket « Leçon » s’ouvre ; elle'
        ' n’est donnée à personne tant qu’un humain ne l’a pas gardée.',
        'serge/memory/recipients.py',
        (
            Param(
                'lesson',
                'text',
                True,
                'La leçon : une règle générale, avec pourquoi.',
            ),
            Param(
                'for',
                'list',
                True,
                'Les invocations qui la recevront, par leur numéro.',
            ),
            Param(
                'replaces',
                'list',
                False,
                'Les numéros des leçons qu’elle remplace (elles seront'
                ' écartées pour tout le monde quand un humain la gardera).',
            ),
        ),
    ),
    Capability(
        'read_lessons',
        'Lire les leçons de chaque invocation',
        'Pour chaque invocation, ses leçons gardées de la plus ancienne (la'
        ' prochaine à partir quand le plafond est atteint) à la plus'
        ' récente ; puis les leçons proposées qui attendent un humain, et'
        ' les anciennes leçons sans destinataire.',
        'serge/memory/recipients.py',
        (),
    ),
    Capability(
        'read_lesson_card',
        'Lire une leçon et ses destinataires',
        'Une leçon : son énoncé, chacune de ses invocations avec le nombre de'
        ' leçons qu’elle a déjà et celle qui partirait, ce qu’elle remplace'
        ' et qui la propose.',
        'serge/memory/recipients.py',
        (Param('lesson_id', 'text', True, 'Le numéro de la leçon.'),),
    ),
    Capability(
        'keep_lesson',
        'Donner une leçon gardée',
        'Une fois la leçon gardée par un humain : ses invocations la'
        ' reçoivent, les leçons qu’elle remplace sont écartées, et chaque'
        ' invocation ne garde que ses leçons les plus récentes, au plus le'
        ' plafond de la page Policy. Sans LLM.',
        'serge/memory/recipients.py',
        (Param('lesson_id', 'text', True, 'Le numéro de la leçon.'),),
    ),
)
