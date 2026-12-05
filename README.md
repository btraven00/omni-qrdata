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
| `benchhub` | [omni-benchhub](https://github.com/omnibenchmark/omni-benchhub) | the same scores as a [BenchHub](https://github.com/SydneyBioX/BenchHub) `BenchmarkInsights` table: `out/benchhub/evalSummary.csv`, `metadata.csv` | `metrics`, `evidence`, `method_label` |
| `report` | [omni-quarto-report](https://github.com/omnibenchmark/omni-quarto-report) | renders `report.Rmd` to `out/reports/report.html` | `template` |

The agent stage receives only the questions and the data files; the key is an input of `score` alone. Rooms cannot
reach GitHub, where the key is published. The QRData data (CC BY-NC 4.0) are not in this repository.

## Run

Needs [pixi](https://pixi.sh); the environment has `ob` (omnibenchmark main, pinned) and apptainer.

```bash
pixi run validate
pixi run bench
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

To publish results, replace `url: .` by the repository URL, pin `commit`, and pin the swissroom image to a `sha-`
tag.

## Inspect the runs

Every question leaves a run folder with the transcript, the system-call trace, the network log and the agent's files:
`out/data.<hash>/agent.swissroom.<hash>/runs/q<index>/`. `out/metrics/runs.tsv` and the last table of the report say
which folder belongs to which agent and repetition (column `dir`); `parameters.json` in the agent folder says it too.

`scripts/runs.py` lists the agent jobs (harness, model, repetition, questions done), asks which ones, and hands their
runs to swissroom. It needs only [uv](https://docs.astral.sh/uv/), which fetches swissroom for it, and it works while
the benchmark is running:

```bash
scripts/runs.py            # swissroom-evidence: tools, programs, libraries and tokens per question, as a table
scripts/runs.py --browser  # swissroom-watch: opens the picked job's runs as notebooks in the browser
```

The viewer shows what the agent was given, then every prompt, message, command and result, with the scripts it
wrote, the hosts it tried to reach and the libraries it loaded.

## Licence and citation

The code is GPL-3.0-or-later (`LICENSE`). The QRData questions and data are CC BY-NC 4.0, are not in this repository,
and keep their own licence. To cite, see `CITATION.cff`: the QRData paper, the QRData repository and swissroom.
