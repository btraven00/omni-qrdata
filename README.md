# omni-qrdata

[QRData](https://github.com/xxxiaol/QRData) (Liu et al., ACL Findings 2024; 411 questions over small data files: 142 of
statistical and 269 of causal reasoning) as an [omnibenchmark](https://docs.omnibenchmark.org) plan, api 0.8.0. Agents
answer inside [swissroom](https://btraven00.github.io/swissroom/) rooms, run through apptainer from swissroom's
published image.

One repository holds the plan and every module (`repository: {url: .}`, entrypoints in `omnibenchmark.yaml`):

| stage | entrypoint | does | parameters |
|---|---|---|---|
| `data` | `modules/data.py` | downloads QRData at a pinned commit, samples questions; writes them without answers, their data files, and the key apart | `n`, `seed`, `type` |
| `agent` | `modules/agent.py` | one room per question; evidence of each in `runs/` next to `answers.jsonl` | `harness`, `model`, `base-url`, `pass-env`, `allow`, `room_env`, `rep` |
| `score` | `modules/score.py` | QRData's rule: a number within 3% of the key, or the keyed choice | |
| `metrics` | `modules/collect.py` | gathers all scores into `out/metrics/runs.tsv` and `questions.tsv` | |
| `report` | [omni-quarto-report](https://github.com/omnibenchmark/omni-quarto-report) | renders `report.Rmd` to `out/reports/report.html` | `template` |

The agent stage receives only the questions and the data files; the key is an input of `score` alone. Rooms cannot
reach GitHub, where the key is published. The QRData data (CC BY-NC 4.0) are not in this repository.

## Run

Needs [pixi](https://pixi.sh); the environment has `ob` (omnibenchmark main, pinned) and apptainer.

```bash
pixi run validate
pixi run bench        # ob run plan.yaml --dirty --cores 4
```

The `fake` agent needs nothing. Real agents need their program in a folder per harness, as real files (not links),
visible in the container (inside this directory it is, with no extra bind), and a credential in the environment:

```bash
mkdir -p harness/claude harness/opencode       # git-ignored
cp -L "$(which claude)" harness/claude/claude
cp -L /path/to/opencode harness/opencode/opencode
export HARNESS_BIN=$PWD/harness
export CLAUDE_CODE_OAUTH_TOKEN=...             # or ANTHROPIC_API_KEY: the claude rows
export LOCAL_LLM_API_KEY=...                  # the opencode row: the variable named by its pass-env
pixi run bench
```

The `opencode` row runs a model on an OpenAI-compatible server (`base-url`); the room is given a way to that server
and nothing else. `rep` repeats every real agent: the list is the `&reps` anchor in `plan.yaml`, and the report
shows the mean and each repetition.

Models and question samples are parameter lists in `plan.yaml`. `room_env` names the pixi manifest of what
the agent finds installed (`room/pixi.toml`: Python and R with the usual statistics packages); it is built once
per run directory and shared.

Agent jobs never overlap: the `agent` stage asks for more cores than `--cores` gives, so each job takes them all.
Scoring and the rest run in parallel.

`--dirty` is needed because the modules are this checkout. To publish results, replace `url: .` by the repository
URL, pin `commit`, and pin the swissroom image to a `sha-` tag.

## Without a registry

To test against a local build of the swissroom image, point the environment at a SIF file or an unpacked image:

```bash
docker build -t swissroom:dev ../swissroom
apptainer build .test/swissroom.sif docker-daemon://swissroom:dev
sed 's#docker://ghcr.io/btraven00/swissroom:main#.test/swissroom.sif#' plan.yaml > plan_local.yaml
pixi run ob run plan_local.yaml --dirty --cores 4
```

## Licence and citation

The code is GPL-3.0-or-later (`LICENSE`). The QRData questions and data are CC BY-NC 4.0, are not in this repository,
and keep their own licence. To cite, see `CITATION.cff`: the QRData paper, the QRData repository and swissroom.
