# Outillage dev — lint, tests, hooks, CI

Après clone : `uv sync --group dev`,
`uv run pre-commit install`, Chromium Playwright, clé OpenRouter
instance. Rien de rouge ne part.

Trois couches, volontairement inégales :

| Couche | Quand | Quoi | Secret |
|---|---|---|---|
| **Commit** | `git commit` | ruff (lint + format du diff), ty, scan secrets | aucun |
| **Push** | `git push` | mêmes gates + LLM OpenRouter réel (quelques minutes ; la suite tourne en CI) | clé locale, jamais affichée |
| **CI GitHub** | PR et push `main` | mêmes gates + suite déterministe **en parallèle** (E2E MC compris) + Chromium | **aucun** — le dépôt est public |
| **Deploy VPS** | merge sur `main` | runner self-hosted `julien-vps` → `scripts/serge-deploy.py` | secrets **sur le VPS**, jamais GitHub |

Rouge à n’importe quelle couche = le git s’arrête (commit, push) ou le
merge est bloqué (check requis `lint tests e2e` sur `main`).
Le deploy VPS part **après** le merge, sur le runner de la machine live.
Détail : [DEPLOY_VPS.md](installation/DEPLOY_VPS.md).

## Branches et PR

Plus de commit ni de push direct sur `main`. En général, une session de
travail = une branche + une PR, de préférence sur une seule idée ; on reste
souple. `main` ne bouge que par merge, CI verte.

```sh
git checkout main && git pull
git checkout -b sujet-court
# ... commits ...
git push -u origin HEAD
gh pr create --base main
```

Nom de branche : `sujet` (un verbe / un objet, ASCII, tirets). Ex.
`hooks-pre-push`, `mc-css-statique`. Pas de `main`, pas de date.

La PR cible `main`. Le check `lint tests e2e` doit être vert. Un humain
valide la fusion (Q77) ; une fois son accord donné, la fusion automatique
de GitHub fait le reste : `gh pr merge --auto --merge` fusionne seul dès
que la CI est verte (réglage « Allow auto-merge » du dépôt, Q128). Après
merge : supprimer la branche, `git checkout main && git pull`.

Admin GitHub peut encore forcer `main` (bypass ruleset) : ne pas s’en
servir, sauf urgence réelle.

## Ce qui tourne où

**Commit** (`.pre-commit-config.yaml`, hooks `pre-commit`) :

- `ruff` + `ruff format` sur `kit/`, `serge/`, `scripts/`, `tests/`
- `ty check` (périmètre charte + `scripts/pre-push-check.py`)
- `scripts/scan-repo-secrets.py`

Pas de `--check` format sur tout le dépôt : reformater `proj_objet.py`
le ferait dépasser 500 lignes. Le hook formate le diff.

**Push** (`scripts/pre-push-check.py`) — le check local, quelques
minutes :

1. Pas de clé OpenRouter (`OPENROUTER_API_KEY` ou
   `~/.config/serge/secrets/openrouter-api-key`) → **push refusé**.
   Les collaborateurs ont la même clé instance.
2. Gates (ruff, ty, scan) — même liste que `scripts/ci.sh`.
   L’instance locale (`SERGE_INSTANCE_FILE`, etc.) est ignorée, et le
   contexte Git hérité du hook (`GIT_DIR`, `GIT_INDEX_FILE`, etc.) est
   retiré avant les contrôles : un test qui crée un dépôt temporaire ne
   modifie jamais le dépôt en cours de push.
3. Puis `tests/test_live_llm.py` avec `SERGE_ENV=test` + la clé
   (1 appel OpenRouter, cap 3). Skip ou rouge → **push refusé**.
   L’overlay `policy.test.yaml` (plafonds 2 €) ne s’applique qu’ici :
   sinon les tests policy voient 2.0 au lieu de 5.0.

La suite déterministe ne tourne plus au push (décision Q128) : elle
prenait un quart d'heure, et la CI la relance de toute façon avant de
laisser fusionner. Pour la lancer en local avant de pousser :
`SERGE_CI=1 uv run python scripts/run-tests-parallel.py` (8 minutes sur
12 processeurs, le 28 novembre 2026).

**CI** (`.github/workflows/ci.yml` → `scripts/ci.sh`) :

- `uv sync --frozen`, Chromium + deps, puis `scripts/ci.sh`
- la suite par `scripts/run-tests-parallel.py` : un processus par fichier
  de test, autant à la fois que de processeurs (4 sur GitHub). Avant, en
  série, elle prenait 29 minutes (Q128). E2E Mission Control requis
  (Chromium skippé = échec), policy prod, pas d’overlay test.
- `SERGE_CI=1`, aucun secret injecté, `SERGE_ENV` unset
- live LLM / Discord / Stripe **skippés** (jamais d'action réelle en CI)
- check GitHub : nom exact `lint tests e2e`

**Deploy** (`.github/workflows/deploy.yml`, push `main` seulement) :

- runner self-hosted `[self-hosted, linux, julien-vps]`
- aucun secret dans Actions ; couple + age sur le VPS
- jamais `pull_request` (dépôt public)

Les callers LLM injectés en test ne lisent plus la clé locale : une
machine sans `~/.config/serge` (Actions) reste verte.

## Hors de ces gates

- Discord live (`tests/test_live_discord.py`) et Stripe canary
  (`tests/test_live_collect.py`) : manuels,
  `SERGE_ENV=test` + leurs propres variables.
- Canary 1 € / activation d’une feature externe : jamais dans un hook.

## Setup (une fois par clone)

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
uv sync --group dev
uv run pre-commit install
uv run playwright install chromium
```

`pre-commit install` pose les deux hooks (commit + push). Sans ça, un
push part sans les gates ni le test LLM réel.

> Worktree git (ex. `/home/serge/serge-kit`) : `.git/hooks` est partagé
> avec le repo principal — ne jamais y installer les hooks kit.
> Hook worktree-local :
>
> ```sh
> git config extensions.worktreeConfig true
> git config --worktree core.hooksPath /abs/path/.githooks
> ```
>
> `.githooks/pre-commit` lance `pre-commit run` avec la config du
> worktree.

## Relancer à la main

```sh
uv run pre-commit run --all-files
uv run pre-commit run pre-push-check --hook-stage pre-push
scripts/ci.sh
```

`scripts/ci.sh` = ce que GitHub exécute (déterministe, zéro secret).
Le pre-push local = les gates de `ci.sh` + le passage OpenRouter.

## Fichiers

| Fichier | Rôle |
|---|---|
| `.pre-commit-config.yaml` | Hooks commit + push |
| `scripts/ci.sh` | Gates + suite déterministe (CI) |
| `scripts/run-tests-parallel.py` | La suite, un processus par fichier de test |
| `scripts/pre-push-check.py` | Check local : gates + LLM réel (clé obligatoire) |
| `.github/workflows/ci.yml` | Actions : PR + `main`, job `lint tests e2e` |
| `.github/workflows/deploy.yml` | Actions : push `main` → VPS `julien-vps` |
| `scripts/serge-deploy.py` | Install vierge ou update + units |
| `docs/installation/DEPLOY_VPS.md` | Runner, couple live, prérequis VPS |
| `scripts/scan-repo-secrets.py` | Interdit un secret versionné |

`uv.lock` est commité. `.venv/` ne l’est pas.

Pour bloquer le merge si la CI est rouge : GitHub → Settings → Rules →
ruleset `main` → Require status checks → `lint tests e2e`.

Règles de code : [CHARTE.md](CHARTE.md).
