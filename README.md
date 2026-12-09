# Amazon CVR Agent

English · [简体中文](README.zh-CN.md)

**`v1.0.0-alpha` · Initial development baseline.** This is a local portfolio project for Amazon marketplace operators and e-commerce analysts who need to decide which conversion drops warrant investigation, review the evidence, and record what to do next. The workbench uses simulated catalog, traffic, orders, and source observations. Final product acceptance is pending.

## What the workbench does

- Monitors 100 simulated ASINs, validates event grain and metric definitions, and exposes conversion trends, abnormal periods, and insufficient data.
- Orders the investigation queue by the potential contribution to pool CVR. Operators can also start an individual review.
- Investigates pricing and promotion, detail-page content, customer reputation, inventory and fulfillment, and the competitive environment.
- Links observations to candidate explanations, flags conflicting or insufficient evidence, and records investigation paths, operating recommendations, and human decisions.
- Carries open episodes and prior hypotheses into the next simulated period, preserving decision history and recording observed recovery.

The result is a prioritized review queue with an auditable record of how each diagnosis was formed. Improvement contribution is a prioritization estimate based on simulated observations.

## Workbench screenshots

Screenshots were captured from the running workbench with simulated data and the local `fixture` policy. The current UI is in Simplified Chinese.

**Monitoring overview**

![Running workbench showing simulated catalog counts, CVR trends, and the investigation queue](docs/screenshots/monitoring.png)

**Diagnostic review**

![Running workbench showing a diagnosis and its traceable evidence](docs/screenshots/diagnosis.png)

## Workflow and architecture

```mermaid
flowchart LR
    A[Seeded catalog and period data] --> B[Data checks and CVR monitoring]
    B --> C[Anomaly episode and investigation queue]
    C --> D[Budgeted agent loop]
    M[Manual review request] --> D
    D <--> E[Five simulated evidence tools]
    D --> F[Evidence validation and recommendations]
    F --> G[Human decision and audit history]
    G --> H[Next period and re-diagnosis]
    H --> B
```

The browser talks to a loopback HTTP server. The Python service coordinates monitoring, queue scheduling, investigation budgets, and the model adapter. SQLite stores accepted monitoring snapshots, anomaly episodes, diagnoses, events, decision notes, and recovery records. The Eval runner uses the monitoring and diagnosis engines with a separate scoring dataset.

| Component | Implementation |
| --- | --- |
| Web workbench | HTML, CSS, vanilla JavaScript, local JSON API |
| Orchestration and statistics | Python 3.12 standard library |
| Persistence | SQLite and Python's built-in `sqlite3` module |
| Agent planner | Reproducible fixture policy or a configurable Chat Completions-compatible provider |
| Verification | Python `unittest`, local HTTP tests, browser acceptance, and a separate Eval runner |

### Monitoring and queueing

Item CVR is ordered units divided by detail-page sessions. Pool CVR uses matching orders and sessions from comparable records. By default, new anomalies use the previous eight daily periods, at least five valid samples with an adjacent pair, and at least 100 sessions per sample. The lower control limit is `max(0, historical mean CVR − 2.66 × mean moving range)`. The current period is excluded from this reference. The default settings are configurable in System Management.

An open episode keeps its original reference and recovery threshold. An observed recovery requires comparable current data, sufficient sessions, and CVR at or above that threshold. Queue priority uses `ASIN sessions / valid pool sessions × (reference CVR − current CVR)`. Equal contribution is resolved by longest duration first, then by ASIN. Auto-dispatch also checks impact thresholds, daily slots, and the shared diagnosis budget.

### Agent planning and human review

On each model turn, the planner receives the anomaly context, relevant prior hypotheses, available dimensions, observations gathered so far, and budget state. The planner can select the next tool, request another line of investigation, or propose a structured stop with a basis for deferred dimensions. The executor admits each dimension at most once, validates the stop basis, and records coverage gaps and budget limits.

The evidence layer verifies source dimension, date, metric, measured values, and direction before using an observation. The model can propose evidence-linked actions and rank them by business impact, evidence reliability, intervenability, urgency, execution cost, and risk. The workbench identifies rule-based follow-up actions when model proposals are unavailable or fail validation. Operators save accept, defer, or reject decisions with a note and execute any subsequent marketplace changes outside the workbench.

### Historical context and re-diagnosis

Advancing the simulated period produces new observations and automatically runs another scan and dispatch pass. The agent can reopen previous candidate explanations and uses current, comparable evidence to retain, revise, or overturn them. Prior hypotheses provide investigation context. The recovery trail records observed CVR relative to the episode threshold. Intervention effects require a separate causal evaluation.

## Repository layout

```text
app/
  server.py, static/       Local API and web workbench
  simulation.py            Seeded catalog, periods, and evidence sources
  monitoring.py            CVR checks, reference statistics, and ranking
  service.py, storage.py   Workflow, budgets, persistence, and history
  engine.py, config.py     Agent loop, evidence checks, and model settings
  evaluation.py            Standalone Eval runner
tests/                    Automated tests
eval_truth.json           Monitoring scenario expectations
eval_cases.json           Calibration, regression, and holdout cases
eval-fixture-r1.json      Offline Eval results and per-case records
agent-trace-r1.json       Representative fixture workbench run
agent-trace.json          Earlier fixture workbench run
docs/screenshots/         Screenshots of the running workbench
.env.example              Model configuration template
VERIFICATION.md           Detailed offline verification record
CHANGELOG.md              Version history
```

## Run locally

Use Python 3.12. The runtime uses only the standard library. Clone the repository or extract its source package and open a terminal in the project directory.

```sh
python -B -X utf8 -m app.server --port 0
```

Open the loopback URL printed by the command. Use `--port 8080` for a fixed port. With a new database, the default seed `42` starts at simulated period 12 and runs an initial scan. The default database is `data/workbench.sqlite3`. Use a separate database to replay with an empty history.

```sh
python -B -X utf8 -m app.server --port 0 --db data/replay.sqlite3 --seed 42 --initial-cycle 12
```

In the default demo, `SIM0000001` and `SIM0000002` receive the first automatic investigations. You can manually investigate `SIM0000003` and `SIM0000004` to see insufficient and conflicting evidence. Advance through periods 13 and 14 to inspect the revised hypothesis and observed recovery for `SIM0000001`.

### Configure a model

In a clean environment, startup uses `fixture`. For live inference, copy [.env.example](.env.example) to `.env`, set `DIAGNOSIS_MODE=llm`, fill in the model settings, and restart.

| Variable | Purpose |
| --- | --- |
| `DIAGNOSIS_MODE` | `fixture` uses deterministic local decisions. `llm` selects provider calls. When unset, model-related variables can trigger live configuration validation. |
| `LLM_BASE_URL` | Service base URL including any version prefix. The adapter appends `/chat/completions` when needed. |
| `LLM_MODEL` | Provider model ID. |
| `LLM_API_KEY` | Bearer credential for your provider. |
| `LLM_ENABLE_THINKING` | Pass `true` or `false` to the endpoint. The `qwen4-max` calibration used `false`. Leave it blank to omit the parameter. |
| `LLM_INPUT_USD_PER_MILLION`, `LLM_OUTPUT_USD_PER_MILLION` | Provider rates in USD per million tokens. Fill in both rates, including explicit `0` where applicable. |

Environment variables override `.env`. The endpoint must accept Bearer authentication, `max_completion_tokens`, and `response_format` with `type: json_object`. It must return a JSON string in `choices[0].message.content`. The workbench surfaces missing configuration or service errors in `llm` mode.

Per-diagnosis defaults are five tools, seven model calls, 30 seconds, and an estimated USD 0.10. Automatic and manual runs share per-period limits. Cost estimates use the configured rates and reserved input/output token bounds. Final charges depend on provider accounting. A provider can continue processing a request after a local timeout.

## Tests and Eval

```sh
python -B -X utf8 -m unittest discover -s tests -v
node --check app/static/app.js
python -B -X utf8 -m app.evaluation --mode fixture --split all --output data/eval-fixture.json
```

Node.js is needed only for the optional JavaScript syntax check. The unit suite includes a live loopback HTTP test. The Eval runner scores routing, evidence, investigation path, boundary handling, history revisions, and usage. It separates calibration, regression, and holdout cases. The runtime receives observations from tools. Expected responses are applied by the evaluator after execution.

| Evidence | Result and scope |
| --- | --- |
| Automated suite | 42 tests passed on December 9, 2026. The model adapter is tested with mocked transport. |
| Offline fixture Eval | The December 9, 2026 run passed 19/19 cases. Calibration 4/4, regression 9/9, holdout 6/6. External model requests were zero. |
| Live LLM calibration | On December 9, 2026, the Alibaba Cloud Beijing endpoint passed the single-request probe and `qwen4-max` passed 4/4 calibration cases with 15 provider requests. Live regression and holdout evaluation are pending. |

After configuring an endpoint, select `--mode llm` explicitly. Run the calibration and regression splits before the holdout split. Record the provider/model, dataset hash, per-case results, token usage and cost in the final report.

```sh
python test_qwen_max.py
python -B -X utf8 -m app.evaluation --mode llm --split calibration --output data/eval-qwen4-max-calibration.json
python -B -X utf8 -m app.evaluation --mode llm --split regression --output data/eval-llm-regression.json
python -B -X utf8 -m app.evaluation --mode llm --split holdout --output data/eval-llm-holdout.json
```

[Verification report](VERIFICATION.md) · [Offline Eval results](eval-fixture-r1.json) · [Representative Agent trace](agent-trace-r1.json)

## Status and limitations

- The alpha baseline includes offline verification of the monitoring and diagnosis workflow. The first-round findings require issue-level acceptance before closure.
- The workbench is a local, single-instance application. It uses simulated data and has no Amazon or marketplace account integration. Period advancement is initiated by the operator.
- The available dimensions and stop criteria depend on the scope and completeness of the simulated sources. Cases can end with partial results, conflicts, or insufficient evidence.
- Recovery decisions depend on the frozen statistical threshold. Older databases can require reconstruction of simulated monitoring snapshots, which the workbench marks as reconstructed.
- Live model planning, recommendation quality, and provider cost have not completed acceptance. The interface and sample traces use simulated data, and the published fixture results measure reproducibility and contract behavior.

## Version policy and issue workflow

| Version | Acceptance gate |
| --- | --- |
| `v1.0.0-alpha` | Initial development baseline recorded with a Git tag. |
| `v1.0.0-beta` | Accept the fixes from the first round of product findings. |
| `v1.0.0-rc.1` | Complete live LLM Eval and final regression testing. |
| `v1.0.0` | Pass final product acceptance and publish the stable release. |
| `v1.1.0` | Next product-feature iteration. |

Reference the corresponding GitHub Issue in both the fix commit and pull request, using `Refs #<number>` while acceptance is pending. Keep the issue open until its acceptance checks pass. Update [CHANGELOG.md](CHANGELOG.md) with each version and document completed work.
