# Amazon CVR Agent

English · [简体中文](README.zh-CN.md)

A local workbench for Amazon marketplace operators and e-commerce analysts to prioritize conversion drops, review evidence, and record follow-up decisions. The demo uses simulated catalog, traffic, orders, and source observations.

**Current status:** `main` contains unreleased work. This documentation covers the product code at [`76f9ea6`](https://github.com/Elaine258/amazon-cvr-agent/commit/76f9ea6cdb5822a3b0d326ceee24ddb848b2809a). The only Git tag, [`v1.0.0-alpha`](https://github.com/Elaine258/amazon-cvr-agent/tree/v1.0.0-alpha), records the earlier baseline at `f64013b`. Final product acceptance is pending.

## What the workbench does

- Monitors 100 simulated ASINs. The 12-day pool CVR chart shows calendar dates, 0.5-percentage-point grid intervals, the latest measured value, and a hover panel with day-over-day changes and comparable sample counts.
- Shows optional local ASIN reference photos as thumbnails with a larger preview. The workbench uses a placeholder when a local photo is missing.
- Orders the investigation queue by the potential contribution to pool CVR. Operators can also start an individual review.
- Investigates pricing and promotion, detail-page content, customer reputation, inventory and fulfillment, and the competitive environment.
- Links observations to candidate explanations, flags conflicting or insufficient evidence, and records investigation paths, operating recommendations, and human decisions.
- Keeps the diagnosis and decision-review lists within reach while scrolling on desktop. The Agent execution trace opens by default during an investigation and collapses to a summary afterward.
- Carries open episodes and prior hypotheses into the next simulated period, preserving decision history and recording observed recovery.

The result is a prioritized review queue with an auditable record of how each diagnosis was formed. Improvement contribution is a prioritization estimate based on simulated observations.

## Workbench screenshots

Captured on December 12, 2026, from the running Simplified Chinese workbench with seed 42, simulated day 12, and the local `fixture` policy. The screenshots use catalog placeholders to match a clean clone.

**Monitoring overview**

![Running workbench showing simulated catalog counts, CVR trends, and the investigation queue](docs/screenshots/monitoring.png)

**Agent diagnosis**

![Agent Diagnosis Center showing the records, execution summary, and investigation evidence](docs/screenshots/diagnosis.png)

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

Item CVR is ordered units divided by detail-page Sessions. Daily pool CVR is comparable ordered units divided by comparable Sessions. A comparable record uses the daily US marketplace detail-page Sessions and ordered-unit definitions, with positive Sessions and a valid unit count. An ASIN with insufficient anomaly history can still contribute a comparable daily record. The trend uses the saved daily CVR from `/api/state` and reads comparable ASIN, Session, and unit counts through the read-only `GET /api/cvr-trend-details` endpoint. Missing day-over-day comparisons display a dash.

By default, new anomalies use the preceding eight daily periods, at least five valid samples with an adjacent pair, and at least 100 Sessions per sample. The lower control limit is `max(0, historical mean CVR − 2.66 × mean moving range)`. The reference uses periods strictly before the current day. Adjust the defaults in **System Management**.

An open episode keeps its original reference and recovery threshold. An observed recovery requires comparable current data, sufficient sessions, and CVR at or above that threshold. Queue priority uses `ASIN sessions / valid pool sessions × (reference CVR − current CVR)`. Equal contribution is resolved by longest duration first, then by ASIN. Auto-dispatch also checks impact thresholds, daily slots, and the shared diagnosis budget.

### Agent planning and human review

On each model turn, the planner receives the anomaly context, relevant prior hypotheses, available dimensions, observations gathered so far, and budget state. The planner can select the next tool, request another line of investigation, or propose a structured stop with a basis for deferred dimensions. The executor admits each dimension at most once, validates the stop basis, and records coverage gaps and budget limits.

The evidence layer verifies source dimension, date, metric, measured values, and direction before using an observation. The model can propose evidence-linked actions and rank them by business impact, evidence reliability, intervenability, urgency, execution cost, and risk. The workbench identifies rule-based follow-up actions when model proposals are unavailable or fail validation. Operators save accept, defer, or reject decisions with a note and execute any subsequent marketplace changes outside the workbench.

### Historical context and re-diagnosis

Advancing the simulated period produces new observations and automatically runs another scan and dispatch pass. The agent can reopen previous candidate explanations and uses current, comparable evidence to retain, revise, or overturn them. Prior hypotheses provide investigation context. The recovery trail records observed CVR relative to the episode threshold. Intervention effects require a separate causal evaluation.

## Repository layout

```text
app/
  server.py, static/                   Local API and web workbench
  simulation.py, monitoring.py         Seeded observations and CVR statistics
  service.py, storage.py               Workflow, budgets, and SQLite history
  engine.py, config.py                 Agent loop, evidence checks, model settings
  vision.py, llm_debug.py              Image comparison and local debug capture
  windows_launcher.py                  Windows launch and stop implementation
  evaluation.py, decision_evaluation.py  Case scoring and action quality replay
tests/                                 Automated tests
eval_truth.json, eval_cases.json        Monitoring and diagnostic cases
eval_r5_cases.json, decision_eval_cases.json  Supplemental cases and Decision Eval rubric
eval-fixture-r1.json, agent-trace*.json  Historical fixture results and traces
docs/eval/, docs/screenshots/           Archived model reports and workbench screenshots
data/                                  Local databases, logs, debug files, and photos (Git-ignored)
start.bat, stop.bat, .env.example        Windows launcher and configuration template
VERIFICATION.md, LOCAL_VERIFICATION.md  Verification history and acceptance checklist
CHANGELOG.md, AGENTS.md                 Version history and development rules
```

## Run locally

Use Python 3.12 or later. The runtime uses the Python standard library and its bundled SQLite driver. The Windows launcher checks for SQLite 3.35 or later with JSON support.

**Offline startup.** Run one of the following from the project directory. The process explicitly selects fixture decisions and disables vision and debug, so it can run alongside an existing live configuration.

```powershell
$env:DIAGNOSIS_MODE = 'fixture'
$env:VISION_ENABLED = 'false'
$env:LLM_DEBUG = 'false'
python -B -X utf8 -m app.server --port 0 --db data/replay.sqlite3
```

```sh
DIAGNOSIS_MODE=fixture VISION_ENABLED=false LLM_DEBUG=false   python -B -X utf8 -m app.server --port 0 --db data/replay.sqlite3
```

Open the printed loopback URL. Use `--port 8080` for a fixed port and Ctrl+C to stop. A new database defaults to seed `42` and simulated period 12, followed by the initial scan. Omit `--db` to use `data/workbench.sqlite3`. For a fresh replay or a different seed, use a separate database with `--seed` and `--initial-cycle`.

**Windows live-model launcher.** Configure the UTF-8 `.env`, then double-click [start.bat](start.bat). It selects `llm` mode, shows the primary model, vision model, and Debug status, and opens the default browser when `http://127.0.0.1:8080/` is ready. It reports port conflicts and pauses on startup errors. Check `data/local-launch.log` for server errors. [stop.bat](stop.bat) lets the active job finish before stopping the service. For an isolated live instance, set `CVR_LOCAL_DB` and `CVR_LOCAL_PORT` in the process environment. Use the same port when stopping that instance.

In the default demo, `SIM0000001` and `SIM0000002` receive the first automatic investigations. You can manually investigate `SIM0000003` and `SIM0000004` to see insufficient and conflicting evidence. Advance through periods 13 and 14 to inspect the revised hypothesis and observed recovery for `SIM0000001`.

### Local catalog photos

Place an optional JPEG reference at `data/product-images/reference/<ASIN>.jpg`, for example `data/product-images/reference/SIM0000001.jpg`. Fresh checkouts display placeholders until photos are added. These display assets are Git-ignored. The vision tool uses its own simulated period pairs from `app/static/vision/` or images uploaded for an independent comparison.

### Configure a model

For live inference, copy [.env.example](.env.example) to `.env`, set `DIAGNOSIS_MODE=llm`, fill in the model settings, and restart. The validated main model was `qwen4-max`.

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

Set `VISION_ENABLED=true` to enable live image comparison. Vision is off by default. Use the provider rates for your billing region in USD per million tokens. Both vision rates are required when enabled. [Configuration template](.env.example)

| Variable | Purpose |
| --- | --- |
| `VISION_MODEL` | Vision model ID, defaults to `qwen3.8-flash`. |
| `VISION_API_KEY`, `VISION_BASE_URL` | Blank values reuse the main model configuration. A different endpoint requires an explicit vision key. |
| `VISION_TIMEOUT`, `VISION_MAX_OUTPUT_TOKENS` | Request timeout in seconds and output token cap, defaulting to 8 seconds and 320 tokens. |
| `VISION_INPUT_USD_PER_MILLION`, `VISION_OUTPUT_USD_PER_MILLION` | Input and output rates for planning and local cost accounting. |

Open **System Management → Independent Image Comparison** to submit a historical and a current PNG/JPEG for the same product, up to 2 MiB per file. In a diagnosis, the primary model can request one comparison under the existing content dimension and shared budgets. The product and diagnosis views show the image provenance, observations, and primary-model review. With Debug enabled, the local record shows both models' prompt, output, validation, image previews, and usage with text copying and JSON export. [Local verification](LOCAL_VERIFICATION.md)

## Tests and Eval

```sh
python -B -X utf8 -m unittest discover -s tests -v
node --check app/static/app.js
python -B -X utf8 -m app.evaluation --mode fixture --split all --output data/eval-fixture.json
python -B -X utf8 -m app.evaluation --mode fixture --split all --case-file eval_r5_cases.json --output data/eval-fixture-supplemental.json
```

Node.js is needed only for the optional JavaScript syntax check. The unit suite includes a live loopback HTTP test. The Eval runner scores routing, evidence, investigation path, boundary handling, history revisions, and usage. It separates calibration, regression, and holdout cases. The runtime receives observations from tools. Expected responses are applied by the evaluator after execution.

| Evidence | Result and scope |
| --- | --- |
| Current automated suite | December 12, 2026. **95/95** passed, including mocked model transport and the loopback API regression for daily CVR sample counts and period advancement. JavaScript syntax check passed. |
| Offline fixture Eval | December 12, 2026. **19/19** original cases passed (4 calibration, 9 regression, 6 original holdout) and **2/2** supplemental cases passed. External model requests were zero. |
| Archived live-model regression | December 10, 2026. Non-thinking `qwen4-max` passed **19/19** original cases and **2/2** supplements. The original holdout cases had already been reviewed during development. |
| Archived Decision Eval | December 10, 2026. Delivered recommendations and rules-only replay each passed **4/4** with the same evidence. An offline rescore on December 12 reproduced the same four-case results. |

The following optional commands make live provider requests when the service is configured. Run calibration before regression and reserve any genuinely unseen cases for a separate assessment. Record the provider, model, dataset hash, per-case scores, and usage.

```sh
python test_qwen_max.py
python -B -X utf8 -m app.evaluation --mode llm --split calibration --output data/eval-qwen4-max-calibration.json
python -B -X utf8 -m app.evaluation --mode llm --split regression --output data/eval-llm-regression.json
python -B -X utf8 -m app.evaluation --mode llm --split holdout --output data/eval-llm-holdout.json
```

[Verification history](VERIFICATION.md) · [Archived live-model report](docs/eval/qwen4-max/final/eval-qwen4-max-final-full.json) · [Decision Eval report](docs/eval/qwen4-max/final/decision-eval-qwen4-max-final.json) · [Historical fixture trace](agent-trace-r1.json)

## Status and limitations

The current frontend and loopback API are covered by offline regression. The archived live-model results describe the December 10 model baseline and simulated cases. Final hands-on product acceptance is pending. [Current UI checks](LOCAL_VERIFICATION.md#当前-main-离线验收) · [Live workbench checklist](LOCAL_VERIFICATION.md#最终收尾人工验收) · [Archived quality and usage results](VERIFICATION.md#最终版本回归)

- The workbench is a local, single-instance simulation. Storefront integration is outside the current scope. The operator advances each period.
- Investigations can end with partial results, conflicts, or insufficient evidence when evidence coverage or budget is limited.
- Recovery uses the episode's frozen statistical threshold. The workbench marks historical simulated monitoring snapshots that had to be reconstructed. Recovery alone cannot establish intervention effects.
- Vision shares the tool, model, time, and cost budget. It may be skipped when operating investigations use the available budget. [Open Issue #10](https://github.com/Elaine258/amazon-cvr-agent/issues/10)

## Version policy and issue workflow

| Version | Acceptance gate |
| --- | --- |
| `v1.0.0-alpha` | Initial development baseline recorded with a Git tag. |
| `v1.0.0-beta` | Accept the fixes from the first round of product findings. |
| `v1.0.0-rc.1` | Complete live LLM Eval and final regression testing. |
| `v1.0.0` | Pass final product acceptance and publish the stable release. |
| `v1.1.0` | Next product-feature iteration. |

The table describes the version gates. The alpha entry is the only Git tag currently recorded. GitHub Issues tracks acceptance of individual fixes. Reference the corresponding issue in both the fix commit and pull request, using `Refs #<number>` while acceptance is pending. After any code change, synchronize the affected documentation and screenshots. [GitHub Issues](https://github.com/Elaine258/amazon-cvr-agent/issues) · [Development rules](AGENTS.md) · [Changelog](CHANGELOG.md)
