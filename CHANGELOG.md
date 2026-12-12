# Changelog

## Unreleased

Changes on `main` after the `v1.0.0-alpha` tag. Final manual product acceptance is pending.

### 2026-12-12 · Documentation and offline recheck

- Synchronized the English and Chinese README, current workbench screenshots, verification records, and GitHub issue status. Added the documentation sync rule to [AGENTS.md](AGENTS.md).
- Rechecked the workbench code with **95/95** automated tests and **19/19** original plus **2/2** supplemental fixture cases. Offline rescoring of the archived Decision Eval reproduced **4/4** for both delivered recommendations and rules-only replay. [Verification](VERIFICATION.md#当前-main-离线回归)

### 2026-12-11 · Workbench updates

- Updated the product pool CVR trend with daily date ticks, a visible formula and comparable sample rules, fixed 0.5 percentage-point scale intervals, and daily hover details. The chart's read-only endpoint uses the original monitoring rules and persisted period settings. [Commit `76f9ea6`](https://github.com/Elaine258/amazon-cvr-agent/commit/76f9ea6cdb5822a3b0d326ceee24ddb848b2809a)
- Kept the diagnosis records and review lists visible in the desktop Agent and Decision Support workspaces. Long lists scroll within their panels, while the detail area scrolls with the page. [Commit `caa8aad`](https://github.com/Elaine258/amazon-cvr-agent/commit/caa8aad)
- Made Agent execution traces collapsible. Finished runs default to a summary with status, elapsed time, and event count. Running traces default to expanded. [Commit `0ee3718`](https://github.com/Elaine258/amazon-cvr-agent/commit/0ee3718)
- Added ASIN reference photos with thumbnails, full-size previews, and placeholders. Optional local display assets remain Git-ignored. [Commit `843e50d`](https://github.com/Elaine258/amazon-cvr-agent/commit/843e50d)
- The December 11 workbench code passed **95/95 offline automated tests**. Browser checks used fixture data, including a full cycle advance and per-day checks of displayed CVR and comparable sample counts. [Verification](VERIFICATION.md) · [Local checks](LOCAL_VERIFICATION.md)

### 2026-12-10 · Dual-model workbench and final Eval candidate

- Added optional `qwen3.8-flash` main-image comparison and local model Debug, including Windows launch and stop scripts for the workbench. [Commit `829a6c6`](https://github.com/Elaine258/amazon-cvr-agent/commit/829a6c6) · [Local verification](LOCAL_VERIFICATION.md)
- Finalized the stop contract so the engine derives deferral proofs from trusted preflight records. The real `holdout-fulfillment-and-competitor` retest passed, and the original live suite passed 19/19 with both frozen supplements passing at the final Eval candidate. [Candidate commit `efe2c26`](https://github.com/Elaine258/amazon-cvr-agent/commit/efe2c26) · [Final Eval archive](docs/eval/qwen4-max/final/) · [Verification](VERIFICATION.md#最终版本回归)
- Matched the primary model's visual assessment to the observed finding. Preserved explicit uncertainty and neutral handling of images with no clear problem. Live paired and workbench checks covered the three outcomes and exposed competition for existing tool slots. [Local acceptance](LOCAL_VERIFICATION.md#最终收尾人工验收) · [Issue #10](https://github.com/Elaine258/amazon-cvr-agent/issues/10)
- Delivered recommendations and the rules-only replay each passed 4/4 in the frozen Decision Eval. The candidate baseline passed 93/93 automated tests. [Decision Eval](docs/eval/qwen4-max/final/decision-eval-qwen4-max-final.json)

### 2026-12-09 · Model validation rounds

- Archived the December 9, 2026 `qwen4-max` live interface probe, calibration Eval report, and Agent Trace. The probe passed, and all four calibration cases passed with 15 live model calls. [Calibration archive](docs/eval/qwen4-max/calibration/) · [Verification results](VERIFICATION.md#qwen4-max-真实模型校准归档)
- Ran the remaining live cases with the existing non-thinking `qwen4-max` configuration. Regression passed 5/9 and holdout passed 1/6. Including calibration, the baseline passed 10/19, with 53 model attempts and 43 parsed responses. Eight failed cases involved decision-response parsing and one reached the time limit. [Full baseline](VERIFICATION.md#qwen4-max-完整真实模型-eval-基线) · [Regression archive](docs/eval/qwen4-max/regression/) · [Holdout archive](docs/eval/qwen4-max/holdout/)
- Archived per-case scoring, action validation and fallbacks, investigation and stop events, known token usage, accounted USD cost, and elapsed time. All 42 automated tests passed at the initial live-evaluation baseline. [Issue #5](https://github.com/Elaine258/amazon-cvr-agent/issues/5)
- Added classified model response errors, redacted trace previews, strict local decision validation, and one budgeted retry per recoverable response. Live diagnosis identified top-level arrays under JSON Object mode and later confirmed truncation under strict Schema. Qwen4-Max Agent requests now use strict Schema with compact JSON output. [Issue #7](https://github.com/Elaine258/amazon-cvr-agent/issues/7)
- Archived four R4 live validation stages alongside the original baseline. The final representative run passed 5/5, and the full run passed 17/19, with 91 validated decisions across 92 attempts. Two business checks remained unresolved in R4. All 60 automated tests passed. [R4 archive](docs/eval/qwen4-max/r4/) · [Verification](VERIFICATION.md#第四轮模型交互可靠性验证)
- Applied trusted preflight exclusions before tool dispatch and recorded the deferral evidence in the trace. Determined diagnosis completion from verified coverage and material evidence gaps while tracking causal uncertainty separately. [Issue #8](https://github.com/Elaine258/amazon-cvr-agent/issues/8) · [Issue #9](https://github.com/Elaine258/amazon-cvr-agent/issues/9)
- Archived fifth-round `qwen4-max` live reports, traces, and costs. The two targeted cases and two frozen supplemental cases passed. The original suite passed 18/19, including 9/9 regression cases. One multi-factor case interrupted synthesis after two schema validation errors. All 74 automated tests passed. [R5 archive](docs/eval/qwen4-max/r5/) · [Verification](VERIFICATION.md#第五轮诊断收尾与-decision-eval)
- Added a frozen four-case Decision Eval for action relevance, priority, and decision boundaries. Delivered recommendations and a rules-only replay each passed 3/4. Three of five model proposals passed validation. Action quality and overall live model acceptance remained pending after R5. [Decision Eval](docs/eval/qwen4-max/r5/decision-eval-qwen4-max-r5.json) · [Issue #4](https://github.com/Elaine258/amazon-cvr-agent/issues/4) · [Issue #5](https://github.com/Elaine258/amazon-cvr-agent/issues/5)

## v1.0.0-alpha · 2026-12-09

Initial development baseline at commit `f64013b`. The workflow was verified with simulated data and the local fixture policy. [Historical Git tag](https://github.com/Elaine258/amazon-cvr-agent/tree/v1.0.0-alpha)

- Added operating monitoring for 100 simulated ASINs.
- Added seeded, dynamic simulation for catalog, operating periods, and investigation sources.
- Added CVR validation, anomaly detection, and persisted episode thresholds.
- Added diagnosis prioritization and automatic or manual scheduling within shared budgets.
- Added an Agent investigation engine with iterative planning, stopping checks, and execution traces.
- Added five investigation tools for pricing and promotions, content, reputation, inventory and fulfillment, and competition.
- Added evidence analysis for candidate explanations, disagreements, and follow-up recommendations.
- Added historical context, cross-period re-diagnosis, and recovery records.
- Added a local web workbench with monitoring, investigation, decision review, and system settings.
- Added automated tests and an offline Eval runner with separate calibration, regression, and holdout cases.
