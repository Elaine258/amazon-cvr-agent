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

Use Python 3.12 or later. The runtime uses only the standard library.

**Windows launcher.** With your existing `.env` configured, double-click [start.bat](start.bat). It shows the primary model, vision model, and Debug status and opens the default browser once `http://127.0.0.1:8080/` is ready. It reports port conflicts and pauses on startup errors. See `data/local-launch.log` for server errors. Double-click [stop.bat](stop.bat) to allow the current job to finish and shut down the project service.

**Manual startup.** Run the following command from the project directory.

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
| `LLM_DEBUG` | Defaults to `false`. Set `true` to save local round-by-round records for finished live-model diagnoses. Restart to apply. |
| `LLM_INPUT_USD_PER_MILLION`, `LLM_OUTPUT_USD_PER_MILLION` | Provider rates in USD per million tokens. Fill in both rates, including explicit `0` where applicable. |

Environment variables override `.env`. The endpoint must accept Bearer authentication and `max_completion_tokens`, and return a JSON string in `choices[0].message.content`. Qwen4-Max diagnoses use strict JSON Schema. Image comparisons use JSON Object mode and local validation of the three observation fields.

Per-diagnosis defaults are five tools, seven model calls, 30 seconds, and an estimated USD 0.10. Automatic and manual runs share per-period limits. Cost estimates use the configured rates and reserved input/output token bounds. Final charges depend on provider accounting. A provider can continue processing a request after a local timeout.

### Inspect live model rounds

Set `LLM_DEBUG=true` in your existing `.env`, restart the service, and run a new diagnosis. Select the completed diagnosis in the **Agent Diagnosis Center**, then expand **LLM Debug**. Each round shows the system and user prompts, raw model output, parsed JSON, validation and rejection details, executed decision, raw tool evidence, and usage. The final diagnosis report is displayed separately. Choose **Export JSON** to download the record.

Debug records are redacted before saving to the Git-ignored `data/debug/` directory. The capture excludes authorization headers and reuses the diagnosis's existing model requests. A record is available after the diagnosis finishes and only for runs captured while debugging is enabled. Setting `LLM_DEBUG=false` and restarting disables the panel and the read endpoint, while existing local files are retained. The displayed cost is an estimate based on configured rates.

### Optional main-image comparison

Set `VISION_ENABLED=true`, `VISION_MODEL=qwen3.8-flash`, and both `VISION_*_USD_PER_MILLION` rates in the existing `.env`. See the [configuration template](.env.example) for the vision timeout and output cap. Blank vision credentials and endpoint reuse the primary model configuration. A distinct vision endpoint requires an explicit vision API key. Vision is off by default.

Open **System Management → Independent Image Comparison** to submit a historical and a current PNG/JPEG for the same product, up to 2 MiB per file. In a diagnosis, the primary model can request one comparison under the existing content dimension and shared budgets. The product and diagnosis views show the image provenance, observations, and primary-model review. With Debug enabled, the local record shows both models' prompt, output, validation, image previews, and usage with text copying and JSON export. [Local verification](LOCAL_VERIFICATION.md)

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

The final verification passed **93/93** automated tests, **19/19** original live-model cases, and **2/2** supplemental cases. Delivered recommendations and the rules-only replay each passed **4/4** in the independent Decision Eval. The Windows workbench, image comparison, debug export, and manual decision flow are ready for hands-on acceptance. Vision shares the existing diagnosis budget and can consume one tool slot or be skipped when operating investigations take priority. [Manual acceptance checklist](LOCAL_VERIFICATION.md#最终收尾人工验收) · [Quality and usage results](VERIFICATION.md#最终版本回归)

- The alpha tag preserves the initial offline baseline. The current branch includes the final regression results and a manual acceptance checklist.
- The workbench is a local, single-instance application. It uses simulated data and has no Amazon or marketplace account integration. Period advancement is initiated by the operator.
- The available dimensions and stop criteria depend on the scope and completeness of the simulated sources. Cases can end with partial results, conflicts, or insufficient evidence.
- Recovery decisions depend on the frozen statistical threshold. Older databases can require reconstruction of simulated monitoring snapshots, which the workbench marks as reconstructed.
- Live model evaluation uses simulated operating data. Product usability and applicability to live operations still require human acceptance. The fixture results document reproducible workflows and contracts.

## Version policy and issue workflow

| Version | Acceptance gate |
| --- | --- |
| `v1.0.0-alpha` | Initial development baseline recorded with a Git tag. |
| `v1.0.0-beta` | Accept the fixes from the first round of product findings. |
| `v1.0.0-rc.1` | Complete live LLM Eval and final regression testing. |
| `v1.0.0` | Pass final product acceptance and publish the stable release. |
| `v1.1.0` | Next product-feature iteration. |

Reference the corresponding GitHub Issue in both the fix commit and pull request, using `Refs #<number>` while acceptance is pending. Keep the issue open until its acceptance checks pass. Update [CHANGELOG.md](CHANGELOG.md) with each version and document completed work.
