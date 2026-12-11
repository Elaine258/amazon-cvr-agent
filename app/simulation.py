"""Seeded operating observations for a fictional 100-ASIN catalog."""

import random
from datetime import date, timedelta
from statistics import median


ORIGIN = date(2026, 11, 25)
DIMENSIONS = ("price", "content", "reputation", "inventory", "competition")
PRODUCTS = (
    ("折叠桌面支架", "办公用品", 24.99),
    ("轻量保温旅行杯", "户外用品", 37.99),
    ("可调节抽屉收纳盒", "家居用品", 28.99),
    ("模块化理线收纳包", "电子配件", 29.99),
    ("带盖玻璃保鲜盒", "厨房用品", 42.99),
    ("可充电阅读灯", "办公用品", 21.99),
    ("便携式户外坐垫", "户外用品", 33.99),
    ("双层便携午餐盒", "厨房用品", 34.99),
    ("可水洗宠物垫", "宠物用品", 26.99),
    ("旅行分类收纳包", "家居用品", 18.99),
    ("随身连接器盒", "电子配件", 23.99),
    ("硅胶折叠便携碗", "宠物用品", 15.99),
)
FINISHES = ("标准款", "砂岩灰", "松针绿", "海军蓝", "暖白", "炭黑", "雾紫", "深棕", "石板蓝")
WEEKLY_SHIFT = (-0.0031, 0.0027, -0.0018, 0.0034, -0.0026, 0.0021, 0.0004)
SOURCES = {
    "price": "模拟 · 商品价格与促销台账",
    "content": "模拟 · 商品详情页发布日志",
    "reputation": "模拟 · 评分与已购评论快照",
    "inventory": "模拟 · FBA 可售库存日报",
    "competition": "模拟 · 同类竞品报价快照",
}
METRICS = {
    "price": ("effective_price_usd", True, 1.0),
    "content": ("customer_visible_media_count", False, 2),
    "reputation": ("rating", False, 0.25),
    "inventory": ("in_stock_percent", False, 10.0),
    "competition": ("competitor_offer_usd", False, 2.0),
}


def _date(cycle):
    return (ORIGIN + timedelta(days=cycle)).isoformat()


def _asin(index):
    return f"SIM{index:07d}"


def _random(seed, index, tag):
    return random.Random(f"{seed}:{index}:{tag}")


def catalog(seed):
    """Return the fictional catalog, with stable identities across cycles."""
    products = {}
    for index in range(1, 101):
        base_index = (index - 1) % len(PRODUCTS)
        name, category, nominal_price = PRODUCTS[base_index]
        variant = FINISHES[(index - 1) // len(PRODUCTS)]
        asin = _asin(index)
        products[asin] = {
            "asin": asin,
            "reference_image_asin": asin,
            "name": f"{name} · {variant}" if index > len(PRODUCTS) else name,
            "category": category,
            "marketplace": "US",
            "currency": "USD",
            "list_price_usd": round(nominal_price + _random(seed, index, "catalog").randint(-2, 2), 2),
            "simulated": True,
        }
    return products


def series(seed, cycle):
    """Generate raw, daily Sessions and ordered units. CVR is computed by monitoring."""
    rows = {}
    for index in range(1, 101):
        base_rng = _random(seed, index, "traffic")
        rng = _random(seed, index, f"traffic:{cycle}")
        volume = base_rng.randint(320, 1170)
        baseline_rate = base_rng.uniform(0.098, 0.162)
        sessions = round(volume * rng.uniform(0.86, 1.14))
        ratio = baseline_rate + WEEKLY_SHIFT[(cycle + index) % 7] + rng.uniform(-0.0003, 0.0003)
        if cycle in (12, 13) and index == 1:
            sessions, ratio = 1540, baseline_rate - (0.067 if cycle == 12 else 0.060)
        elif cycle in (12, 13) and index == 2:
            sessions, ratio = 1420, baseline_rate - 0.056
        elif cycle == 12 and index in (3, 4, 7, 8):
            sessions, ratio = 820, baseline_rate - (0.041 + 0.002 * (index % 3))
        elif 12 <= cycle <= 14 and index == 5:
            sessions, ratio = 1040, baseline_rate - 0.046
        elif cycle >= 15 and index == _rotating_index(cycle):
            sessions, ratio = 1290, baseline_rate - 0.055

        asin = _asin(index)
        rows[asin] = {
            "asin": asin,
            "cycle": cycle,
            "date": _date(cycle),
            "sessions": sessions,
            "units": None if (index, cycle) == (6, 12) else round(sessions * ratio),
            "marketplace": "US",
            "sessions_basis": "detail_page_sessions",
            "units_basis": "ordered_units",
            "period_grain": "day",
            "simulated": True,
        }
    return rows


def _rotating_index(cycle):
    return 30 + (cycle - 15) % 71


def _operations(seed, index, cycle):
    name, _, nominal_price = PRODUCTS[(index - 1) % len(PRODUCTS)]
    list_price = round(nominal_price + _random(seed, index, "catalog").randint(-2, 2), 2)
    review_rng = _random(seed, index, "rating")
    rating = round(review_rng.uniform(4.3, 4.8), 1)
    ratings_count = review_rng.randint(75, 345)
    daily_rng = _random(seed, index, f"observations:{cycle}")
    coupon = 0
    if index == 1 and cycle == 12:
        list_price = round(list_price + 8, 2)
    if index == 2 and cycle in (12, 13):
        media_count, version, updated = 2, 2, _date(12)
    elif index == 2 and cycle >= 14:
        media_count, version, updated = 6, 3, _date(14)
    else:
        media_count, version, updated = 6, 1, _date(0)

    rating_drop = index == 5 and 12 <= cycle <= 14
    if rating_drop:
        rating = round(rating - 0.6, 1)

    delays = (index, cycle) in ((1, 13), (4, 12), (7, 12))
    if cycle >= 15 and index == _rotating_index(cycle):
        delays = True
    availability = round(daily_rng.uniform(97, 100), 1)
    deliver_days = 2
    stock_units = daily_rng.randint(180, 340)
    if delays:
        availability, deliver_days, stock_units = 58.0, 7, 18

    rival_price = round(nominal_price * 0.98, 2)
    rival_coupon = 0
    if index == 2 and cycle in (12, 13):
        rival_coupon = 25
    elif index == 8 and cycle == 12:
        rival_coupon = 22

    return {
        "price": {
            "list_price_usd": list_price,
            "coupon_pct": coupon,
            "effective_price_usd": round(list_price * (1 - coupon / 100), 2),
        },
        "content": {
            "listing_title": name,
            "version": version,
            "published_on": updated,
            "customer_visible_media_count": media_count,
        },
        "reputation": {
            "rating": rating,
            "rating_count": ratings_count + max(cycle, 0) * 2 + (10 if rating_drop else 0),
            "recent_verified_review_sample": (
                ["连续两次收货后发现盖子关不紧。", "密封圈无法卡回去，放入包里会漏水。"] if rating_drop
                else ["收到后试用了几次，与页面描述相符。", "包装完整，使用方便。"]
            ),
        },
        "inventory": {
            "in_stock_percent": availability,
            "sellable_units": stock_units,
            "delivery_days": deliver_days,
            "coverage": "美国站本商品的全部 FBA 日报覆盖区域",
        },
        "competition": {
            "competitor_id": f"SIMCOMP{index:03d}",
            "competitor_list_price_usd": rival_price,
            "competitor_coupon_pct": rival_coupon,
            "competitor_offer_usd": round(rival_price * (1 - rival_coupon / 100), 2),
        },
    }


def _observation(asin, cycle, dimension, current, prior, source, conflict=False):
    metric, higher_is_risk, threshold = METRICS[dimension]
    observed_value = current[metric]
    reference = round(median(entry[metric] for entry in prior), 2)
    last_value = prior[-1][metric]
    direction = 1 if higher_is_risk else -1
    if (observed_value - reference) * direction >= threshold:
        signal = "risk"
    elif (observed_value - last_value) * direction <= -threshold or conflict:
        signal = "counter"
    else:
        signal = "neutral"
    observed_text, reference_text = _display_values(metric, observed_value, reference)
    facts = {
        "metric": metric,
        "signal": signal,
        "current": observed_value,
        "reference": reference,
        "previous_day": last_value,
        "reference_from": _date(max(0, cycle - 7)),
        "reference_to": _date(max(0, cycle - 1)),
        "observed": current,
        "previous_snapshot": prior[-1],
    }
    return {
        "id": f"{asin}:{cycle}:{dimension}:{'checkout' if conflict else 'primary'}",
        "source": source,
        "observed_at": _date(cycle),
        "summary": f"{observed_text}，前序窗口中位数 {reference_text}。{_detail(dimension, current, prior[-1])}",
        "comparable": True,
        "facts": facts,
        "dimension": dimension,
        "simulated": True,
    }


def _display_values(metric, observed, reference):
    if metric.endswith("_usd"):
        return f"到手价 USD {observed:.2f}", f"USD {reference:.2f}"
    if metric == "in_stock_percent":
        return f"可售覆盖 {observed:.1f}%", f"{reference:.1f}%"
    if metric == "rating":
        return f"综合评分 {observed:.1f} 星", f"{reference:.1f} 星"
    return f"用户可见媒体 {observed} 项", f"{reference:g} 项"


def _detail(dimension, current, previous):
    if dimension == "price":
        return f"当日促销券 {current['coupon_pct']}%，前一日到手价 USD {previous['effective_price_usd']:.2f}。"
    if dimension == "content":
        return f"页面版本 {current['version']}，发布于 {current['published_on']}。"
    if dimension == "reputation":
        review = current["recent_verified_review_sample"][0]
        return f"共有 {current['rating_count']} 条评分，近期评价样本「{review}」"
    if dimension == "inventory":
        return f"可售库存 {current['sellable_units']} 件，预计 {current['delivery_days']} 天送达。"
    return f"可比竞品 {current['competitor_id']}，当日促销券 {current['competitor_coupon_pct']}%。"


def _catalog_index(asin):
    index = int(asin.removeprefix("SIM"))
    if not 1 <= index <= 100 or asin != _asin(index):
        raise ValueError(f"Unknown simulated ASIN: {asin}")
    return index


def _missing_comparisons(index, cycle):
    return (index, cycle) == (3, 12) or cycle <= 0


def dimensions_availability(_seed, asin, cycle):
    """Report known source gaps without opening any investigation dimension."""
    if not _missing_comparisons(_catalog_index(asin), cycle):
        return {}
    return {dimension: {"id": f"{asin}:{cycle}:{dimension}:availability", "status": "unavailable",
                        "source": SOURCES[dimension], "observed_at": _date(cycle)} for dimension in DIMENSIONS}


def evidence(seed, asin, cycle, dimension):
    """Expose comparable, dated business observations through one selected dimension."""
    if dimension not in DIMENSIONS:
        raise ValueError(f"Unknown investigation dimension: {dimension}")
    index = _catalog_index(asin)

    source = SOURCES[dimension]
    if _missing_comparisons(index, cycle):
        return [{
            "id": f"{asin}:{cycle}:{dimension}:missing",
            "source": source,
            "observed_at": _date(cycle),
            "summary": "当期或前序窗口缺少可比快照，无法判断该维度的变化。",
            "comparable": False,
            "facts": {"signal": "unknown", "metric": METRICS[dimension][0], "coverage": "missing"},
            "dimension": dimension,
            "simulated": True,
        }]

    current = _operations(seed, index, cycle)[dimension]
    prior = [_operations(seed, index, period)[dimension] for period in range(max(0, cycle - 7), cycle)]
    observations = [_observation(asin, cycle, dimension, current, prior, source)]
    if (index, cycle, dimension) == (4, 12, "inventory"):
        checkout = {**current, "in_stock_percent": 99.1, "sellable_units": 227, "delivery_days": 2}
        observations.append(_observation(
            asin, cycle, dimension, checkout, prior, "模拟 · FBA 履约系统同口径快照", conflict=True,
        ))
    return observations
