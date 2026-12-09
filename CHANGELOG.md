# Changelog

## Unreleased

- Archived the December 9, 2026 `qwen4-max` live interface probe, calibration Eval report, and Agent Trace. The probe passed, and all four calibration cases passed with 15 live model calls. [Calibration archive](docs/eval/qwen4-max/calibration/) · [Verification results](VERIFICATION.md#qwen4-max-真实模型校准归档)
- Recorded model and fallback action counts, per-case outcomes, token usage, estimated USD cost, and elapsed time. Live regression, holdout evaluation, and final acceptance remain tracked in [Issue #5](https://github.com/Elaine258/amazon-cvr-agent/issues/5).

## v1.0.0-alpha

Initial development baseline. Workflow verification has been performed with simulated data and a local fixture policy. Final product acceptance is pending.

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
