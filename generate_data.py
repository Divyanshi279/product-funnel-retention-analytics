"""
Create the synthetic user/event data for this project.

This is not real company data. I made it so the analysis can be run
end to end and every number in the README can be checked.

User journey I modelled:
    sign_up -> profile_created -> portfolio_created
            -> portfolio_published -> portfolio_shared -> converted

"Converted" means the user got a first enquiry through their portfolio
or upgraded to a paid plan.

I made the channels different in volume, conversion and retention on
purpose, so channel quality (not just volume) can be compared.
"""

from __future__ import annotations

import os

import numpy as np
import pandas as pd

SEED = 42
N_USERS = 14_000
START = pd.Timestamp("2026-06-01")          # a Monday
SIGNUP_WEEKS = 18                            # cohorts W/C 1 Jun .. 28 Sep 2026
OBSERVE_WEEKS = 10                           # activity tracked 10 weeks post-signup

# channel: (share of sign-ups, funnel multiplier, retention multiplier, campaign)
CHANNELS = {
    "Organic Search":   (0.24, 1.03, 1.05, "seo_portfolio_templates"),
    "LinkedIn":         (0.18, 1.07, 1.09, "linkedin_professional_identity"),
    "Instagram":        (0.22, 0.92, 0.90, "instagram_creator_stories"),
    "Referral":         (0.10, 1.12, 1.14, "member_invites"),
    "Paid Ads":         (0.18, 0.86, 0.84, "paid_search_generic"),
    "Campus Community": (0.08, 0.97, 0.96, "campus_ambassadors"),
}

SEGMENTS = ["Student", "Professional", "Creator", "Small Business"]
SEGMENT_P = [0.38, 0.34, 0.18, 0.10]
COUNTRIES = ["India", "UAE", "United States", "United Kingdom", "Other"]
COUNTRY_P = [0.72, 0.08, 0.08, 0.05, 0.07]

# Base step-conversion probabilities (before channel/device adjustment)
BASE_P = {
    "profile_created": 0.80,
    "portfolio_created": 0.63,
    "portfolio_published": 0.72,
    "portfolio_shared": 0.49,
    "converted": 0.36,
}
FUNNEL_STEPS = list(BASE_P.keys())


def clip(p: float) -> float:
    return float(min(max(p, 0.02), 0.97))


def generate() -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(SEED)

    channel_names = list(CHANNELS)
    channel_p = np.array([CHANNELS[c][0] for c in channel_names])
    channel_p = channel_p / channel_p.sum()

    # Sign-ups grow week on week (marketing ramp), with weekly noise.
    week_weights = np.linspace(0.65, 1.45, SIGNUP_WEEKS) * rng.normal(1, 0.06, SIGNUP_WEEKS)
    week_weights = week_weights / week_weights.sum()
    signup_week = rng.choice(SIGNUP_WEEKS, size=N_USERS, p=week_weights)
    signup_day = rng.integers(0, 7, N_USERS)
    signup_hour = rng.choice(np.arange(24), size=N_USERS,
                             p=np.array([1, 1, 1, 1, 1, 2, 3, 4, 5, 6, 6, 6,
                                         6, 6, 6, 6, 6, 7, 8, 9, 9, 8, 5, 3]) /
                             np.sum([1, 1, 1, 1, 1, 2, 3, 4, 5, 6, 6, 6,
                                     6, 6, 6, 6, 6, 7, 8, 9, 9, 8, 5, 3]))
    signup_ts = (START + pd.to_timedelta(signup_week * 7 + signup_day, unit="D")
                 + pd.to_timedelta(signup_hour, unit="h")
                 + pd.to_timedelta(rng.integers(0, 60, N_USERS), unit="m"))

    channels = rng.choice(channel_names, size=N_USERS, p=channel_p)
    # Instagram / Paid skew mobile; LinkedIn / Organic skew desktop.
    mobile_p = np.array([{"Instagram": 0.86, "Paid Ads": 0.74, "Campus Community": 0.70,
                          "Referral": 0.62, "Organic Search": 0.55, "LinkedIn": 0.44}[c]
                         for c in channels])
    devices = np.where(rng.random(N_USERS) < mobile_p, "Mobile", "Desktop")
    segments = rng.choice(SEGMENTS, size=N_USERS, p=SEGMENT_P)
    countries = rng.choice(COUNTRIES, size=N_USERS, p=COUNTRY_P)

    users = pd.DataFrame({
        "user_id": [f"u{100000 + i}" for i in range(N_USERS)],
        "signup_ts": signup_ts,
        "cohort_week": START + pd.to_timedelta(signup_week * 7, unit="D"),
        "channel": channels,
        "campaign": [CHANNELS[c][3] for c in channels],
        "device": devices,
        "segment": segments,
        "country": countries,
    })

    users["published_ts"] = pd.NaT
    users["activated"] = False
    funnel_mult = np.array([CHANNELS[c][1] for c in channels])
    retention_mult = np.array([CHANNELS[c][2] for c in channels])
    # Building a portfolio is harder on a small screen.
    device_mult = np.where(devices == "Mobile", 0.93, 1.05)

    events: list[dict] = []

    def add(uid: str, ts: pd.Timestamp, event: str) -> None:
        events.append({"user_id": uid, "event_ts": ts, "event_name": event})

    for i, row in users.iterrows():
        uid, ts = row["user_id"], row["signup_ts"]
        add(uid, ts, "sign_up")

        # ---- funnel -----------------------------------------------------
        current_ts, reached_publish = ts, False
        for step in FUNNEL_STEPS:
            mult = funnel_mult[i] * (device_mult[i] if step in
                                     ("portfolio_created", "portfolio_published") else 1.0)
            if rng.random() >= clip(BASE_P[step] * mult):
                break
            # Later steps take longer: minutes for profile, hours/days after.
            delay_h = rng.lognormal(mean=np.log(2 if step == "profile_created" else 14),
                                    sigma=1.1)
            current_ts = current_ts + pd.Timedelta(hours=float(delay_h))
            add(uid, current_ts, step)
            if step == "portfolio_published":
                reached_publish = True
                users.loc[i, "published_ts"] = current_ts

        activated = reached_publish and (users.loc[i, "published_ts"] - ts).days < 7
        users.loc[i, "activated"] = bool(activated)

        # ---- weekly activity / retention --------------------------------
        # W0 is the sign-up week. Activity decays with cohort age; activated
        # users and high-quality channels decay far more slowly.
        for wk in range(OBSERVE_WEEKS + 1):
            if wk == 0:
                p_active = 0.96
            else:
                base = 0.55 * np.exp(-0.22 * (wk - 1)) + 0.08
                p_active = clip(base * retention_mult[i] * (1.35 if activated else 0.70))
            if rng.random() < p_active:
                n_sessions = 1 + rng.poisson(1.6 if activated else 0.6)
                for _ in range(n_sessions):
                    day = rng.integers(0, 7)
                    sess_ts = (row["cohort_week"] + pd.Timedelta(days=int(wk * 7 + day),
                               hours=int(rng.integers(7, 23))))
                    if sess_ts < ts:
                        sess_ts = ts + pd.Timedelta(hours=1)
                    add(uid, sess_ts, "session")
                    if reached_publish and rng.random() < 0.35:
                        add(uid, sess_ts + pd.Timedelta(minutes=20), "portfolio_edited")
                    if reached_publish and rng.random() < 0.22:
                        add(uid, sess_ts + pd.Timedelta(minutes=40), "portfolio_viewed")

    events_df = (pd.DataFrame(events)
                 .sort_values(["user_id", "event_ts"])
                 .reset_index(drop=True))
    users["published_ts"] = pd.to_datetime(users.get("published_ts"))
    users["activated"] = users["activated"].fillna(False).astype(bool)
    return users, events_df


def main() -> None:
    users, events = generate()
    os.makedirs("data", exist_ok=True)
    users.to_csv("data/users.csv", index=False)
    events.to_csv("data/events.csv", index=False)
    print(f"users : {len(users):,}  ({users['signup_ts'].min().date()} .. "
          f"{users['signup_ts'].max().date()})")
    print(f"events: {len(events):,}")
    print(events["event_name"].value_counts().to_string())


if __name__ == "__main__":
    main()
