#!/usr/bin/env python3
"""Deterministic synthetic data generator for ecommerce-attribution-dbt.

Generates four reproducible CSVs consumed by dbt seeds:

    seeds/raw_sessions.csv
    seeds/raw_touchpoints.csv
    seeds/raw_orders.csv
    seeds/raw_ad_spend.csv

The generator uses only the Python standard library (Python 3.11+), a fixed
random seed (42), and no network or third-party calls. Re-running it always
produces byte-identical output.

Business profile
----------------
Synthetic DACH direct-to-consumer brand "SpreeGoods Berlin", EUR currency, and a
180-day business window spanning 2025-10-01 through 2026-03-31 (182 calendar
days inclusive). Journeys follow a realistic funnel:
    meta_ads discovery -> email assist -> google_ads / organic close.

Intentionally injected anomalies (cleaned later in the staging layer)
---------------------------------------------------------------------
* ~0.5% exact duplicate touchpoints
* ~1% messy channel casing / surrounding whitespace in touchpoints
* ~94% completed / ~3% cancelled / ~3% refunded orders
* ~4% of completed orders with no touchpoint inside the 30-day lookback window
"""

from __future__ import annotations

import bisect
import csv
import math
import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

# --------------------------------------------------------------------------
# Global configuration
# --------------------------------------------------------------------------
RANDOM_SEED = 42

WINDOW_START = date(2025, 10, 1)
WINDOW_END = date(2026, 3, 31)  # inclusive -> 182 calendar days

TARGET_SESSIONS = 18_000
TARGET_USERS = 7_500
NO_SESSION_USERS = 200
TARGET_TOUCHPOINT_BASE = 23_880
TARGET_DUPLICATE_TOUCHPOINTS = 120

SEEDS_DIR = Path(__file__).resolve().parent.parent / "seeds"

CHANNELS = ["meta_ads", "google_ads", "email", "organic"]

COUNTRY_WEIGHTS = [("DE", 0.72), ("AT", 0.16), ("CH", 0.12)]
DEVICE_WEIGHTS = [("mobile", 0.62), ("desktop", 0.30), ("tablet", 0.08)]

# Monday = 0, Sunday = 6. Retail demand lifts toward the weekend.
WEEKDAY_FACTOR = {0: 0.95, 1: 1.00, 2: 1.02, 3: 1.05, 4: 1.15, 5: 1.22, 6: 0.88}
# Seasonal demand by calendar month (December gifting lift, January slump).
MONTH_FACTOR = {10: 1.00, 11: 1.08, 12: 1.28, 1: 0.90, 2: 0.94, 3: 1.03}

TOUCHPOINT_TYPES = ["ad_click", "email_click", "organic_visit", "retargeting_click"]

SESSION_COUNT_WEIGHTS = [(1, 0.35), (2, 0.28), (3, 0.17), (4, 0.10), (5, 0.06), (6, 0.04)]
TOUCHPOINT_COUNT_WEIGHTS = [(1, 0.72), (2, 0.22), (3, 0.06)]

DISCOVERY_CHANNEL_WEIGHTS = [
    ("meta_ads", 0.45), ("google_ads", 0.20), ("email", 0.05), ("organic", 0.30),
]
ASSIST_CHANNEL_WEIGHTS = [
    ("meta_ads", 0.15), ("google_ads", 0.40), ("email", 0.25), ("organic", 0.20),
]

AOV_OPTIONS = [
    (39.90, 0.10), (49.90, 0.16), (54.90, 0.14), (64.90, 0.14), (74.90, 0.12),
    (89.90, 0.10), (99.90, 0.09), (119.90, 0.09), (149.90, 0.06),
]

ORDER_STATUS_WEIGHTS = [("completed", 0.94), ("cancelled", 0.03), ("refunded", 0.03)]

UTC = timezone.utc
LOOKBACK_DAYS = 30


@dataclass(frozen=True)
class Campaign:
    campaign_id: str
    campaign_name: str
    channel: str
    daily_ref_spend: float
    beta: float
    base_fraction: float


# Daily reference spend is calibrated so that blended ROAS lands around 1.7-2.0
# at the target order volume, while the exponents keep meta_ads (0.75) with a
# higher marginal ROAS than saturated google_ads (0.50).
CAMPAIGNS = [
    Campaign("meta_prospecting_upper", "Meta Prospecting Upper Funnel", "meta_ads", 210.0, 0.75, 0.62),
    Campaign("meta_retargeting_q4", "Meta Retargeting Q4", "meta_ads", 65.0, 0.75, 0.38),
    Campaign("google_brand_search", "Google Brand Search", "google_ads", 90.0, 0.50, 0.45),
    Campaign("google_nonbrand_search", "Google Non-Brand Search", "google_ads", 130.0, 0.50, 0.55),
    Campaign("email_newsletter_blast", "Email Newsletter Blast", "email", 12.5, 0.45, 0.65),
    Campaign("email_abandoned_cart", "Email Abandoned Cart Flow", "email", 7.5, 0.45, 0.35),
    Campaign("organic_blog_seo", "Organic Blog SEO", "organic", 0.0, 0.40, 0.60),
    Campaign("organic_direct_referral", "Organic Direct Referral", "organic", 0.0, 0.40, 0.40),
]

CAMPAIGN_BY_ID = {campaign.campaign_id: campaign for campaign in CAMPAIGNS}
CAMPAIGNS_BY_CHANNEL = defaultdict(list)
for _campaign in CAMPAIGNS:
    CAMPAIGNS_BY_CHANNEL[_campaign.channel].append(_campaign)

CHANNEL_BETA = {"meta_ads": 0.75, "google_ads": 0.50, "email": 0.45, "organic": 0.40}
CHANNEL_ORDER_BASE = {"meta_ads": 5.0, "google_ads": 4.2, "email": 1.5, "organic": 2.5}
CHANNEL_REF_SPEND = {
    channel: sum(campaign.daily_ref_spend for campaign in CAMPAIGNS_BY_CHANNEL[channel])
    for channel in CHANNELS
}

LANDING_PAGES = {
    "meta_ads": ["/lp/meta-prospecting", "/collection/new-arrivals", "/collection/home-living"],
    "google_ads": ["/search", "/collection/bestsellers", "/product/spree-tote"],
    "email": ["/lp/newsletter", "/collection/seasonal-edit", "/lp/cart-recovery"],
    "organic": ["/", "/blog/interior-trends-2026", "/collection/sustainable-living"],
}

UTM_SOURCE = {"meta_ads": "meta", "google_ads": "google", "email": "newsletter", "organic": "google"}
UTM_MEDIUM = {"meta_ads": "cpc", "google_ads": "cpc", "email": "email", "organic": "organic"}

# --------------------------------------------------------------------------
# Generic helpers
# --------------------------------------------------------------------------
def enumerate_days() -> list[date]:
    """Return every calendar day in the inclusive reporting window."""
    days = []
    current = WINDOW_START
    while current <= WINDOW_END:
        days.append(current)
        current += timedelta(days=1)
    return days


def weighted_choice(rng: random.Random, options):
    """Pick a value from [(value, weight), ...] using weighted sampling."""
    threshold = rng.random()
    cumulative = 0.0
    for value, weight in options:
        cumulative += weight
        if threshold <= cumulative:
            return value
    return options[-1][0]


def weighted_index(rng: random.Random, weights: list[float]) -> int:
    """Pick an index from a list of non-negative weights."""
    total = sum(weights)
    target = rng.random() * total
    cumulative = 0.0
    for index, weight in enumerate(weights):
        cumulative += weight
        if target <= cumulative:
            return index
    return len(weights) - 1


def sample_poisson(rng: random.Random, lam: float) -> int:
    """Draw a Poisson sample with Knuth's algorithm (small lambdas only)."""
    if lam <= 0.0:
        return 0
    limit = math.exp(-lam)
    count = 0
    product = 1.0
    while True:
        count += 1
        product *= rng.random()
        if product <= limit:
            return count - 1


def format_timestamp(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%S+00:00")


def format_money(value: float) -> str:
    return f"{round(value, 2):.2f}"


def format_bool(value: bool) -> str:
    return "true" if value else "false"


def day_index(value: date) -> int:
    return (value - WINDOW_START).days


def messy_channel(rng: random.Random, channel: str) -> str:
    """Return a deliberately messy variant of a clean channel value."""
    variants = [
        f" {channel} ",
        channel.upper(),
        channel.replace("_", " ").title(),
        channel.title(),
        "  " + channel,
    ]
    return variants[rng.randrange(len(variants))]


def touchpoint_type_for(rng: random.Random, channel: str) -> str:
    """Map a channel to one of the four allowed touchpoint types."""
    if channel == "meta_ads":
        return "retargeting_click" if rng.random() < 0.30 else "ad_click"
    if channel == "google_ads":
        return "ad_click"
    if channel == "email":
        return "email_click"
    return "organic_visit"


# --------------------------------------------------------------------------
# Ad spend: 8 campaigns x 182 calendar days = 1,456 rows.
# Concave spend response is encoded in CHANNEL_BETA: higher beta (meta_ads 0.75)
# yields a higher marginal ROAS than a saturated channel (google_ads 0.50).
# --------------------------------------------------------------------------
def generate_ad_spend(rng: random.Random, days: list[date]):
    rows = []
    channel_daily_spend: dict[str, dict[date, float]] = {
        channel: defaultdict(float) for channel in CHANNELS
    }
    campaign_daily_spend: dict[str, dict[date, float]] = {
        campaign.campaign_id: defaultdict(float) for campaign in CAMPAIGNS
    }

    for current_day in days:
        month_factor = MONTH_FACTOR[current_day.month]
        weekday_factor = WEEKDAY_FACTOR[current_day.weekday()]
        for campaign in CAMPAIGNS:
            if campaign.channel == "organic":
                spend = 0.0
                impressions = 0
                clicks = 0
            else:
                noise = rng.uniform(0.92, 1.08)
                spend = round(campaign.daily_ref_spend * month_factor * weekday_factor * noise, 2)
                impressions = int(spend * rng.uniform(55.0, 75.0))
                clicks = int(impressions * rng.uniform(0.012, 0.035))

            rows.append({
                "spend_date": current_day.isoformat(),
                "channel": campaign.channel,
                "campaign_id": campaign.campaign_id,
                "campaign_name": campaign.campaign_name,
                "impressions": impressions,
                "clicks": clicks,
                "spend_eur": format_money(spend),
            })
            channel_daily_spend[campaign.channel][current_day] += spend
            campaign_daily_spend[campaign.campaign_id][current_day] = spend

    rows.sort(key=lambda row: (row["spend_date"], row["channel"], row["campaign_id"]))
    return rows, channel_daily_spend, campaign_daily_spend


# --------------------------------------------------------------------------
# Users and sessions
# --------------------------------------------------------------------------
def generate_users(rng: random.Random):
    """Build the user universe: journey users plus no-session (lapsed) users."""
    users = []
    for index in range(1, TARGET_USERS + 1):
        users.append({
            "user_id": f"U{index:06d}",
            "country_code": weighted_choice(rng, COUNTRY_WEIGHTS),
            "device_type": weighted_choice(rng, DEVICE_WEIGHTS),
        })

    no_session_users = []
    start_index = TARGET_USERS + 1
    for offset in range(NO_SESSION_USERS):
        user_id = f"U{start_index + offset:06d}"
        users.append({
            "user_id": user_id,
            "country_code": weighted_choice(rng, COUNTRY_WEIGHTS),
            "device_type": weighted_choice(rng, DEVICE_WEIGHTS),
        })
        no_session_users.append(user_id)

    users_by_id = {user["user_id"]: user for user in users}
    return users, users_by_id, no_session_users


def assign_session_counts(rng: random.Random) -> list[int]:
    """Assign 1-6 sessions to each journey user, summing to TARGET_SESSIONS."""
    counts = [weighted_choice(rng, SESSION_COUNT_WEIGHTS) for _ in range(TARGET_USERS)]
    total = sum(counts)
    repair_index = 0
    while total < TARGET_SESSIONS:
        position = repair_index % TARGET_USERS
        if counts[position] < 6:
            counts[position] += 1
            total += 1
        repair_index += 1
    while total > TARGET_SESSIONS:
        position = repair_index % TARGET_USERS
        if counts[position] > 1:
            counts[position] -= 1
            total -= 1
        repair_index += 1
    return counts


def generate_sessions(rng: random.Random, days: list[date], users: list[dict],
                      channel_daily_spend: dict):
    # Session intensity follows total paid spend (concave), so sessions cluster
    # on high-spend days without being perfectly linear in spend.
    session_weights = []
    for current_day in days:
        total_spend = sum(channel_daily_spend[channel][current_day] for channel in CHANNELS)
        session_weights.append(max(total_spend, 1.0) ** 0.7)

    counts = assign_session_counts(rng)
    sessions = []
    for user, count in zip(users[:TARGET_USERS], counts):
        day_positions = sorted(weighted_index(rng, session_weights) for _ in range(count))
        previous_end = None
        for position, day_position in enumerate(day_positions):
            if position == 0:
                channel = weighted_choice(rng, DISCOVERY_CHANNEL_WEIGHTS)
            else:
                channel = weighted_choice(rng, ASSIST_CHANNEL_WEIGHTS)
            current_date = days[day_position]
            start = datetime(
                current_date.year, current_date.month, current_date.day,
                rng.randint(7, 21), rng.randint(0, 59), rng.randint(0, 59), tzinfo=UTC,
            )
            if previous_end is not None and start <= previous_end:
                start = previous_end + timedelta(minutes=rng.randint(2, 120))
                if start.date() > WINDOW_END:
                    start = datetime(WINDOW_END.year, WINDOW_END.month, WINDOW_END.day,
                                    23, 0, 0, tzinfo=UTC)
                    if start <= previous_end:
                        start = previous_end + timedelta(seconds=30)
            duration_seconds = rng.randint(60, 2400)
            end = start + timedelta(seconds=duration_seconds)
            if end.date() > WINDOW_END:
                end = datetime(WINDOW_END.year, WINDOW_END.month, WINDOW_END.day,
                               23, 59, 59, tzinfo=UTC)
            if end <= start:
                end = start + timedelta(seconds=60)

            campaign_choices = [
                (campaign.campaign_id, campaign.base_fraction)
                for campaign in CAMPAIGNS_BY_CHANNEL[channel]
            ]
            campaign_id = weighted_choice(rng, campaign_choices)
            sessions.append({
                "user_id": user["user_id"],
                "user_country": user["country_code"],
                "user_device": user["device_type"],
                "started": start,
                "ended": end,
                "channel": channel,
                "campaign_id": campaign_id,
                "campaign_name": CAMPAIGN_BY_ID[campaign_id].campaign_name,
                "day_index": day_index(current_date),
                "landing_page": rng.choice(LANDING_PAGES[channel]),
                "touchpoint_count": 0,
                "is_bounced": False,
            })
            previous_end = end

    sessions.sort(key=lambda session: session["started"])
    for index, session in enumerate(sessions, start=1):
        session["session_id"] = f"S{index:08d}"
    return sessions


# --------------------------------------------------------------------------
# Touchpoints: exact base count, then duplicates and messy channels injected.
# --------------------------------------------------------------------------
def build_touchpoint(session: dict, event_time: datetime, counter: int,
                     rng: random.Random) -> dict:
    return {
        "touchpoint_id": f"T{counter:08d}",
        "session_id": session["session_id"],
        "user_id": session["user_id"],
        "event_timestamp": event_time,
        "channel": session["channel"],
        "campaign_id": session["campaign_id"],
        "campaign_name": session["campaign_name"],
        "utm_source": UTM_SOURCE[session["channel"]],
        "utm_medium": UTM_MEDIUM[session["channel"]],
        "touchpoint_type": touchpoint_type_for(rng, session["channel"]),
    }


def generate_touchpoints(rng: random.Random, sessions: list[dict]):
    counts = [weighted_choice(rng, TOUCHPOINT_COUNT_WEIGHTS) for _ in sessions]
    total = sum(counts)
    repair_index = 0
    while total < TARGET_TOUCHPOINT_BASE:
        position = repair_index % len(sessions)
        if counts[position] < 3:
            counts[position] += 1
            total += 1
        repair_index += 1
    while total > TARGET_TOUCHPOINT_BASE:
        position = repair_index % len(sessions)
        if counts[position] > 1:
            counts[position] -= 1
            total -= 1
        repair_index += 1

    touchpoints = []
    counter = 0
    for session, count in zip(sessions, counts):
        session["touchpoint_count"] = count
        session["is_bounced"] = bool(count == 1 and rng.random() < 0.55)
        duration = max(int((session["ended"] - session["started"]).total_seconds()), 1)
        offsets = sorted(rng.randint(0, duration) for _ in range(count))
        for offset in offsets:
            event_time = session["started"] + timedelta(seconds=offset)
            counter += 1
            touchpoints.append(build_touchpoint(session, event_time, counter, rng))

    # Inject ~1% messy channel casing / whitespace into the base rows.
    messy_count = round(0.01 * len(touchpoints))
    messy_positions = rng.sample(range(len(touchpoints)), messy_count)
    for position in messy_positions:
        touchpoints[position]["channel"] = messy_channel(rng, touchpoints[position]["channel"])

    # Inject ~0.5% exact duplicate rows (same touchpoint_id, same values).
    duplicate_positions = rng.sample(range(len(touchpoints)), TARGET_DUPLICATE_TOUCHPOINTS)
    for position in duplicate_positions:
        touchpoints.append(dict(touchpoints[position]))

    touchpoints.sort(key=lambda row: (row["touchpoint_id"], row["event_timestamp"]))
    return touchpoints, messy_count


# --------------------------------------------------------------------------
# Orders: spend-response driven, attributed to real sessions where tracked.
# --------------------------------------------------------------------------
def build_channel_index(sessions: list[dict]):
    index = {}
    for channel in CHANNELS:
        entries = sorted(
            (session["day_index"], position)
            for position, session in enumerate(sessions)
            if session["channel"] == channel
        )
        index[channel] = {
            "days": [entry[0] for entry in entries],
            "positions": [entry[1] for entry in entries],
        }
    return index


def choose_session_position(rng: random.Random, index: dict, channel: str,
                            target_day: int, lookback: int):
    entry = index[channel]
    days_list = entry["days"]
    if not days_list:
        return None
    low = bisect.bisect_left(days_list, target_day - lookback)
    high = bisect.bisect_right(days_list, target_day)
    if high <= low:
        return None
    return entry["positions"][rng.randrange(low, high)]


def sample_order_stubs(rng: random.Random, days: list[date],
                       channel_daily_spend: dict, campaign_daily_spend: dict):
    """Sample per campaign-day order counts from the concave spend response."""
    stubs = []
    paid_channels = ["meta_ads", "google_ads", "email"]
    for target_day, current_day in enumerate(days):
        for channel in paid_channels:
            spend = channel_daily_spend[channel][current_day]
            ref_spend = CHANNEL_REF_SPEND[channel]
            ratio = spend / ref_spend if ref_spend else 0.0
            lam = CHANNEL_ORDER_BASE[channel] * (ratio ** CHANNEL_BETA[channel])
            campaign_weights = [
                (campaign.campaign_id, campaign_daily_spend[campaign.campaign_id][current_day] ** campaign.beta)
                for campaign in CAMPAIGNS_BY_CHANNEL[channel]
            ]
            total_weight = sum(weight for _, weight in campaign_weights) or 1.0
            for campaign_id, weight in campaign_weights:
                draws = sample_poisson(rng, lam * weight / total_weight)
                for _ in range(draws):
                    stubs.append({
                        "day_index": target_day,
                        "order_date": current_day,
                        "channel": channel,
                        "campaign_id": campaign_id,
                    })

        demand = MONTH_FACTOR[current_day.month] * (
            0.6 * WEEKDAY_FACTOR[current_day.weekday()] + 0.4
        )
        organic_lambda = CHANNEL_ORDER_BASE["organic"] * demand * rng.uniform(0.9, 1.1)
        for campaign in CAMPAIGNS_BY_CHANNEL["organic"]:
            draws = sample_poisson(rng, organic_lambda * campaign.base_fraction)
            for _ in range(draws):
                stubs.append({
                    "day_index": target_day,
                    "order_date": current_day,
                    "channel": "organic",
                    "campaign_id": campaign.campaign_id,
                })

    return stubs


def materialize_orders(rng: random.Random, stubs: list[dict], sessions: list[dict],
                       users_by_id: dict, no_session_users: list[str]):
    """Turn order stubs into full order records with users, revenue and time."""
    last_session_day = defaultdict(lambda: -1)
    for session in sessions:
        if session["day_index"] > last_session_day[session["user_id"]]:
            last_session_day[session["user_id"]] = session["day_index"]

    dormant_sorted = sorted(
        (last_day, user_id)
        for user_id, last_day in last_session_day.items()
        if last_day <= 20
    )
    dormant_days = [entry[0] for entry in dormant_sorted]
    dormant_uids = [entry[1] for entry in dormant_sorted]

    index = build_channel_index(sessions)

    orders = []
    untracked_count = 0
    for stub in stubs:
        target_day = stub["day_index"]
        current_day = stub["order_date"]
        channel = stub["channel"]

        status = weighted_choice(rng, ORDER_STATUS_WEIGHTS)
        untracked = status == "completed" and rng.random() < 0.04

        if untracked:
            untracked_count += 1
            user_id = None
            if target_day >= 51:
                threshold = target_day - 31
                eligible = bisect.bisect_right(dormant_days, threshold)
                if eligible > 0:
                    user_id = dormant_uids[rng.randrange(eligible)]
            if user_id is None:
                user_id = no_session_users[rng.randrange(len(no_session_users))]
        else:
            position = choose_session_position(rng, index, channel, target_day, LOOKBACK_DAYS)
            if position is None:
                entry = index[channel]
                if entry["positions"]:
                    position = entry["positions"][rng.randrange(len(entry["positions"]))]
                else:
                    position = rng.randrange(len(sessions))
            user_id = sessions[position]["user_id"]

        user = users_by_id[user_id]
        order_time = datetime(
            current_day.year, current_day.month, current_day.day,
            rng.randint(8, 22), rng.randint(0, 59), rng.randint(0, 59), tzinfo=UTC,
        )

        gross = weighted_choice(rng, AOV_OPTIONS)
        if rng.random() < 0.55:
            discount = 0.0
        else:
            discount = round(gross * rng.uniform(0.05, 0.30), 2)
        shipping = 0.0 if gross >= 69.90 else rng.choice([4.90, 5.90, 6.90])
        net_revenue = round(gross - discount, 2)
        cogs = round(gross * rng.uniform(0.30, 0.38), 2)

        orders.append({
            "user_id": user_id,
            "order_timestamp": order_time,
            "order_status": status,
            "gross_revenue_eur": gross,
            "discount_eur": discount,
            "shipping_eur": shipping,
            "net_revenue_eur": net_revenue,
            "cogs_eur": cogs,
            "country_code": user["country_code"],
            "channel": channel,
            "campaign_id": stub["campaign_id"],
        })

    orders.sort(key=lambda order: order["order_timestamp"])
    seen_users = set()
    for position, order in enumerate(orders, start=1):
        order["order_id"] = f"O{position:06d}"
        order["is_first_order"] = order["user_id"] not in seen_users
        seen_users.add(order["user_id"])

    return orders, untracked_count


# --------------------------------------------------------------------------
# CSV writers
# --------------------------------------------------------------------------
def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_sessions(sessions: list[dict]) -> None:
    fieldnames = [
        "session_id", "user_id", "session_started_at", "session_ended_at",
        "channel", "campaign_id", "device_type", "country_code",
        "landing_page", "is_bounced",
    ]
    rows = []
    for session in sessions:
        rows.append({
            "session_id": session["session_id"],
            "user_id": session["user_id"],
            "session_started_at": format_timestamp(session["started"]),
            "session_ended_at": format_timestamp(session["ended"]),
            "channel": session["channel"],
            "campaign_id": session["campaign_id"],
            "device_type": session["user_device"],
            "country_code": session["user_country"],
            "landing_page": session["landing_page"],
            "is_bounced": format_bool(session["is_bounced"]),
        })
    write_csv(SEEDS_DIR / "raw_sessions.csv", fieldnames, rows)


def write_touchpoints(touchpoints: list[dict]) -> None:
    fieldnames = [
        "touchpoint_id", "session_id", "user_id", "event_timestamp", "channel",
        "campaign_id", "campaign_name", "utm_source", "utm_medium",
        "touchpoint_type",
    ]
    rows = []
    for touchpoint in touchpoints:
        rows.append({
            "touchpoint_id": touchpoint["touchpoint_id"],
            "session_id": touchpoint["session_id"],
            "user_id": touchpoint["user_id"],
            "event_timestamp": format_timestamp(touchpoint["event_timestamp"]),
            "channel": touchpoint["channel"],
            "campaign_id": touchpoint["campaign_id"],
            "campaign_name": touchpoint["campaign_name"],
            "utm_source": touchpoint["utm_source"],
            "utm_medium": touchpoint["utm_medium"],
            "touchpoint_type": touchpoint["touchpoint_type"],
        })
    write_csv(SEEDS_DIR / "raw_touchpoints.csv", fieldnames, rows)


def write_orders(orders: list[dict]) -> None:
    fieldnames = [
        "order_id", "user_id", "order_timestamp", "order_status",
        "gross_revenue_eur", "discount_eur", "shipping_eur", "net_revenue_eur",
        "cogs_eur", "is_first_order", "country_code",
    ]
    rows = []
    for order in orders:
        rows.append({
            "order_id": order["order_id"],
            "user_id": order["user_id"],
            "order_timestamp": format_timestamp(order["order_timestamp"]),
            "order_status": order["order_status"],
            "gross_revenue_eur": format_money(order["gross_revenue_eur"]),
            "discount_eur": format_money(order["discount_eur"]),
            "shipping_eur": format_money(order["shipping_eur"]),
            "net_revenue_eur": format_money(order["net_revenue_eur"]),
            "cogs_eur": format_money(order["cogs_eur"]),
            "is_first_order": format_bool(order["is_first_order"]),
            "country_code": order["country_code"],
        })
    write_csv(SEEDS_DIR / "raw_orders.csv", fieldnames, rows)


def write_ad_spend(spend_rows: list[dict]) -> None:
    fieldnames = [
        "spend_date", "channel", "campaign_id", "campaign_name",
        "impressions", "clicks", "spend_eur",
    ]
    write_csv(SEEDS_DIR / "raw_ad_spend.csv", fieldnames, spend_rows)


# --------------------------------------------------------------------------
# Summary and invariant checks
# --------------------------------------------------------------------------
def print_summary(days, sessions, touchpoints, orders, spend_rows, messy_count,
                  untracked_count):
    line = "=" * 78
    session_channels = Counter(session["channel"] for session in sessions)
    order_channels = Counter(order["channel"] for order in orders)
    status_counts = Counter(order["order_status"] for order in orders)
    country_counts = Counter(session["user_country"] for session in sessions)

    spend_by_channel = defaultdict(float)
    for row in spend_rows:
        spend_by_channel[row["channel"]] += float(row["spend_eur"])

    net_revenue_by_channel = defaultdict(float)
    for order in orders:
        if order["order_status"] == "completed":
            net_revenue_by_channel[order["channel"]] += order["net_revenue_eur"]

    total_spend = sum(spend_by_channel.values())
    total_net = sum(net_revenue_by_channel.values())
    campaign_count = len({row["campaign_id"] for row in spend_rows})

    print(line)
    print("Synthetic data summary - SpreeGoods Berlin (seed 42)")
    print(line)
    print(f"Window              : {days[0].isoformat()} -> {days[-1].isoformat()} "
          f"({len(days)} calendar days)")
    print(f"raw_sessions        : {len(sessions):,} rows")
    print(f"raw_touchpoints     : {len(touchpoints):,} rows "
          f"({len(touchpoints) - TARGET_DUPLICATE_TOUCHPOINTS:,} base + "
          f"{TARGET_DUPLICATE_TOUCHPOINTS:,} duplicates)")
    print(f"raw_orders          : {len(orders):,} rows")
    print(f"raw_ad_spend        : {len(spend_rows):,} rows "
          f"({campaign_count} campaigns x {len(days)} days)")
    print("")
    print(f"Journey users       : {TARGET_USERS:,} "
          f"(mean {len(sessions) / TARGET_USERS:.2f} sessions/user)")
    print(f"No-session users    : {NO_SESSION_USERS:,}")
    print("")
    print("Session channel mix:")
    for channel in CHANNELS:
        share = session_channels[channel] / len(sessions) * 100
        print(f"  {channel:<12}: {session_channels[channel]:>6,} ({share:5.1f}%)")
    print("Country mix (sessions):")
    for country in ("DE", "AT", "CH"):
        share = country_counts[country] / len(sessions) * 100
        print(f"  {country:<12}: {country_counts[country]:>6,} ({share:5.1f}%)")
    print("")
    print("Order status mix:")
    for status in ("completed", "cancelled", "refunded"):
        share = status_counts[status] / len(orders) * 100
        print(f"  {status:<12}: {status_counts[status]:>6,} ({share:5.1f}%)")
    print("")
    print("Channel economics (completed orders):")
    print(f"  {'channel':<12}{'orders':>8}{'spend EUR':>14}{'net rev EUR':>14}{'ROAS':>8}")
    for channel in CHANNELS:
        spend = spend_by_channel[channel]
        roas = net_revenue_by_channel[channel] / spend if spend else 0.0
        print(f"  {channel:<12}{order_channels[channel]:>8,}{spend:>14,.2f}"
              f"{net_revenue_by_channel[channel]:>14,.2f}{roas:>8.2f}")
    blended_roas = total_net / total_spend if total_spend else 0.0
    print("")
    print(f"Total spend         : {total_spend:,.2f} EUR")
    print(f"Total net revenue   : {total_net:,.2f} EUR")
    print(f"Blended ROAS        : {blended_roas:.2f}")
    print("")
    print("Injected anomalies:")
    print(f"  Duplicate touchpoints : {TARGET_DUPLICATE_TOUCHPOINTS:,}")
    print(f"  Messy channel rows    : {messy_count:,}")
    completed = max(status_counts["completed"], 1)
    print(f"  Untracked completed   : {untracked_count:,} "
          f"({untracked_count / completed * 100:.1f}% of completed)")
    print(line)


def validate(sessions, touchpoints, orders, spend_rows) -> None:
    """Assert the hard invariants that keep the seeds referentially sound."""
    assert len(sessions) == TARGET_SESSIONS, "session row count mismatch"
    assert len(touchpoints) == TARGET_TOUCHPOINT_BASE + TARGET_DUPLICATE_TOUCHPOINTS
    assert len(spend_rows) == 8 * 182, "ad spend must cover 8 campaigns x 182 days"
    assert 2_200 <= len(orders) <= 2_600, "order volume drifted outside tolerance"
    assert len({row["spend_date"] for row in spend_rows}) == 182

    session_bounds = {
        session["session_id"]: (session["started"], session["ended"])
        for session in sessions
    }
    for session in sessions:
        assert session["started"] < session["ended"], session["session_id"]

    for touchpoint in touchpoints:
        start, end = session_bounds[touchpoint["session_id"]]
        assert start <= touchpoint["event_timestamp"] <= end, touchpoint["touchpoint_id"]
        assert touchpoint["touchpoint_type"] in TOUCHPOINT_TYPES

    for order in orders:
        assert order["order_status"] in ("completed", "cancelled", "refunded")
        expected_net = round(order["gross_revenue_eur"] - order["discount_eur"], 2)
        assert order["net_revenue_eur"] == expected_net, order["order_id"]

    assert len({row["campaign_id"] for row in spend_rows}) == 8


def main() -> int:
    rng = random.Random(RANDOM_SEED)
    days = enumerate_days()

    spend_rows, channel_daily_spend, campaign_daily_spend = generate_ad_spend(rng, days)
    users, users_by_id, no_session_users = generate_users(rng)
    sessions = generate_sessions(rng, days, users, channel_daily_spend)
    touchpoints, messy_count = generate_touchpoints(rng, sessions)
    stubs = sample_order_stubs(rng, days, channel_daily_spend, campaign_daily_spend)
    orders, untracked_count = materialize_orders(
        rng, stubs, sessions, users_by_id, no_session_users
    )

    validate(sessions, touchpoints, orders, spend_rows)

    write_sessions(sessions)
    write_touchpoints(touchpoints)
    write_orders(orders)
    write_ad_spend(spend_rows)

    print_summary(days, sessions, touchpoints, orders, spend_rows, messy_count,
                  untracked_count)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
