"""Deterministic conversion monitoring and business-impact ranking."""

from statistics import fmean, mean


SESSION_SCOPE = {
    "marketplace": "US",
    "sessions_basis": "detail_page_sessions",
    "period_grain": "day",
}


def _integer_at_least(value, minimum):
    return type(value) is int and value >= minimum


def _valid_sessions(record):
    return (
        _integer_at_least(record.get("sessions"), 0)
        and all(record.get(field) == expected for field, expected in SESSION_SCOPE.items())
    )


def _valid_units(record):
    return record.get("units_basis") == "ordered_units" and _integer_at_least(record.get("units"), 0)


def _historical_samples(asin, current_cycle, history, window, min_sessions):
    if type(current_cycle) is not int:
        return []
    samples = {}
    for period in history:
        record = period.get(asin)
        if record is None or type(record.get("cycle")) is not int:
            continue
        cycle = record["cycle"]
        if not current_cycle - window <= cycle < current_cycle:
            continue
        if _valid_sessions(record) and _valid_units(record) and record["sessions"] >= max(1, min_sessions):
            samples[cycle] = record["units"] / record["sessions"]
    return sorted(samples.items())


def _reference(asin, record, history, settings):
    samples = _historical_samples(
        asin, record.get("cycle"), history, settings["history_window"], settings["min_sessions"],
    )
    movements = [
        abs(value - previous)
        for (earlier, previous), (later, value) in zip(samples, samples[1:])
        if later == earlier + 1
    ]
    sufficient_history = len(samples) >= settings["min_history"] and bool(movements)
    baseline = mean(value for _, value in samples) if sufficient_history else None
    average_moving_range = fmean(movements) if sufficient_history else None
    lcl = max(0.0, baseline - 2.66 * average_moving_range) if sufficient_history else None
    return baseline, lcl, len(samples), average_moving_range


def _episode_view(episode, cycle):
    if episode is None:
        return None
    return {
        "status": "open",
        "opened_cycle": episode["opened_cycle"],
        "recovered_cycle": None,
        "duration_cycles": cycle - episode["opened_cycle"] + 1,
        "reference_cvr": episode["reference_cvr"],
        "recovery_threshold_cvr": episode["reference_lcl"],
        "opening_cvr": episode["opening_cvr"],
        "relative_gap": None,
    }


def _assess(asin, record, history, settings, total_sessions, episode):
    valid_sessions = _valid_sessions(record)
    valid_units = _valid_units(record)
    sessions = record.get("sessions")
    cvr = record["units"] / sessions if valid_sessions and valid_units and sessions else None
    min_sessions = max(1, settings["min_sessions"])
    if episode is None:
        baseline, lcl, history_points, moving_range = _reference(asin, record, history, settings)
    else:
        baseline, lcl = episode["reference_cvr"], episode["reference_lcl"]
        history_points, moving_range = episode["reference_history_points"], episode["reference_moving_range"]
        min_sessions = max(min_sessions, episode["reference_min_sessions"])
    episode_view = _episode_view(episode, record.get("cycle"))
    result = {
        **record,
        "asin": asin,
        "cvr": cvr,
        "baseline": baseline,
        "lcl": lcl,
        "history_points": history_points,
        "average_moving_range": moving_range,
        "contribution": None,
        "priority": None,
        "status": "insufficient",
        "episode": episode_view,
    }
    if not valid_sessions:
        return {**result, "quality_code": "invalid_sessions", "quality": "缺少有效 Sessions 或流量口径不一致。"}
    if not valid_units:
        return {**result, "quality_code": "invalid_units", "quality": "缺少有效订购件数或订购口径不一致。"}
    if sessions < min_sessions:
        return {
            **result,
            "quality_code": "low_volume",
            "quality": f"当期 Sessions 少于 {min_sessions}，暂不评估异常。",
        }
    if lcl is None:
        return {
            **result,
            "quality_code": "short_history",
            "quality": f"历史有效样本 {history_points} 期，需至少 {settings['min_history']} 期及相邻样本。",
        }

    result.update(status="normal", quality_code="ok", quality="当期口径与历史样本通过检查。")
    if cvr < lcl:
        result.update(status="anomaly", contribution=sessions / total_sessions * (baseline - cvr))
        if episode_view is None:
            episode_view = _episode_view({
                "opened_cycle": record["cycle"], "reference_cvr": baseline,
                "reference_lcl": lcl, "opening_cvr": cvr,
            }, record["cycle"])
    elif episode_view is not None:
        episode_view.update(status="recovered", recovered_cycle=record["cycle"])
    if episode_view is not None:
        episode_view["relative_gap"] = (baseline - cvr) / baseline
        result["episode"] = episode_view
    return result


def scan(current, history, settings, *, episodes=None):
    """Assess the current cycle using prior observations or a persisted pre-episode reference."""
    if episodes is None:
        episodes = {}
    total_sessions = sum(record["sessions"] for record in current.values() if _valid_sessions(record))
    rows = [
        _assess(asin, record, history, settings, total_sessions, episodes.get(asin))
        for asin, record in current.items()
    ]
    ranked = sorted(
        (row for row in rows if row["status"] == "anomaly"),
        key=lambda row: (-row["contribution"], -row["episode"]["duration_cycles"], row["asin"]),
    )
    for index, row in enumerate(ranked, 1):
        row["priority"] = index

    comparable = [row for row in rows if row["cvr"] is not None]
    comparable_sessions = sum(row["sessions"] for row in comparable)
    comparable_units = sum(row["units"] for row in comparable)
    return {
        "rows": rows,
        "ranked": ranked,
        "summary": {
            "total": len(rows),
            "normal": sum(row["status"] == "normal" for row in rows),
            "anomaly": len(ranked),
            "insufficient": sum(row["status"] == "insufficient" for row in rows),
            "total_sessions": total_sessions,
            "comparable_sessions": comparable_sessions,
            "units": comparable_units,
            "cvr": comparable_units / comparable_sessions if comparable_sessions else None,
            "coverage": comparable_sessions / total_sessions if total_sessions else None,
        },
    }
