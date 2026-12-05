# omni-qrdata

[QRData](https://github.com/xxxiaol/QRData) (Liu et al., ACL Findings 2024; 411 questions of statistical and causal
reasoning over small data files) as an [omnibenchmark](https://docs.omnibenchmark.org) plan, api 0.8.0. Agents
answer inside [swissroom](https://btraven00.github.io/swissroom/) rooms, run through apptainer from swissroom's
published image.

One repository holds the plan and every module (`repository: {url: .}`, entrypoints in `omnibenchmark.yaml`):

| stage | entrypoint | does | parameters |
|---|---|---|---|
| `data` | `modules/data.py` | downloads QRData at a pinned commit, samples questions; writes them without answers, their data files, and the key apart | `n`, `seed`, `type` |
| `agent` | `modules/agent.py` | one room per question; evidence of each in `runs/` next to `answers.jsonl` | `harness`, `model`, `room_env`, `allow` |
| `score` | `modules/score.py` | QRData's rule: a number within 3% of the key, or the keyed choice | |
| `metrics` | `modules/collect.py` | gathers all scores into `out/metrics/runs.tsv` and `questions.tsv` | |
| `report` | [omni-quarto-report](https://github.com/omnibenchmark/omni-quarto-report) | renders `report.Rmd` to `out/reports/report.html` | `template` |

The agent stage receives only the questions and the data files; the key is an input of `score` alone. Rooms cannot
reach GitHub, where the key is published. The QRData data (CC BY-NC 4.0) are not in this repository.

## Run

Needs [pixi](https://pixi.sh); the environment has `ob` (omnibenchmark main, pinned) and apptainer.

```bash
pixi run validate
pixi run bench        # ob run benchmark.yaml --dirty --cores 4
```

The `fake` agent needs nothing. For `claude`, name the folder holding the `claude` binary (a real file, not a link),
bind it into the container and export a credential:

```bash
export HARNESS_BIN=/path/to/dir/with/claude
export CLAUDE_CODE_OAUTH_TOKEN=...        # or ANTHROPIC_API_KEY
pixi run bench -- --apptainer-args "--bind $HARNESS_BIN"
```

Models and question samples are parameter lists in `benchmark.yaml`. `room_env` names the pixi manifest of what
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
sed 's#docker://ghcr.io/btraven00/swissroom:main#.test/swissroom.sif#' benchmark.yaml > benchmark_local.yaml
pixi run ob run benchmark_local.yaml --dirty --cores 4
```
