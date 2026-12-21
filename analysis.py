"""
Funnel and retention analysis for the portfolio platform project.

Reads data/users.csv and data/events.csv (synthetic, see
generate_data.py), loads them into SQLite, runs the SQL in
sql/metrics.sql as a cross-check, and writes summary CSVs and
charts to outputs/.

Run:  python generate_data.py && python analysis.py
"""

from __future__ import annotations

import json
import os
import sqlite3

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

OUT = "outputs"
NAVY, TEAL, AMBER, GREY = "#16324f", "#1b998b", "#e9a03b", "#8a94a6"
plt.rcParams.update({"font.family": "DejaVu Sans", "axes.edgecolor": GREY,
                     "axes.labelcolor": NAVY, "xtick.color": NAVY,
                     "ytick.color": NAVY, "text.color": NAVY})

FUNNEL = ["sign_up", "profile_created", "portfolio_created",
          "portfolio_published", "portfolio_shared", "converted"]
LABELS = {"sign_up": "Signed up", "profile_created": "Profile created",
          "portfolio_created": "Portfolio created",
          "portfolio_published": "Portfolio published",
          "portfolio_shared": "Portfolio shared", "converted": "Converted*"}


def load() -> tuple[pd.DataFrame, pd.DataFrame, sqlite3.Connection]:
    users = pd.read_csv("data/users.csv", parse_dates=["signup_ts", "cohort_week", "published_ts"])
    events = pd.read_csv("data/events.csv", parse_dates=["event_ts"])
    con = sqlite3.connect(":memory:")
    users.assign(signup_ts=users["signup_ts"].astype(str),
                 cohort_week=users["cohort_week"].dt.date.astype(str)).to_sql(
        "users", con, index=False)
    events.assign(event_ts=events["event_ts"].astype(str)).to_sql(
        "events", con, index=False)
    return users, events, con


def funnel_table(events: pd.DataFrame, users: pd.DataFrame,
                 group: str | None = None) -> pd.DataFrame:
    """Users reaching each funnel step, overall or by a user attribute."""
    reached = (events[events["event_name"].isin(FUNNEL)]
               .drop_duplicates(["user_id", "event_name"])
               .merge(users[["user_id", group]] if group else users[["user_id"]],
                      on="user_id"))
    if group:
        counts = (reached.groupby([group, "event_name"])["user_id"].nunique()
                  .unstack(fill_value=0).reindex(columns=FUNNEL, fill_value=0))
    else:
        counts = reached.groupby("event_name")["user_id"].nunique().reindex(FUNNEL).to_frame("users").T
    step_conv = counts.div(counts.shift(1, axis=1)) * 100
    return counts, step_conv


def cohort_retention(users: pd.DataFrame, events: pd.DataFrame,
                     max_week: int = 8) -> pd.DataFrame:
    """% of each weekly cohort with >=1 session in week k after sign-up week."""
    sessions = events[events["event_name"] == "session"].merge(
        users[["user_id", "cohort_week"]], on="user_id")
    sessions["week_index"] = ((sessions["event_ts"] - sessions["cohort_week"])
                              .dt.days // 7)
    active = (sessions[sessions["week_index"].between(0, max_week)]
              .drop_duplicates(["user_id", "week_index"])
              .merge(users[["user_id", "cohort_week"]], on="user_id",
                     suffixes=("", "_u")))
    sizes = users.groupby("cohort_week")["user_id"].nunique()
    matrix = (active.groupby(["cohort_week", "week_index"])["user_id"].nunique()
              .unstack(fill_value=0).reindex(columns=range(max_week + 1), fill_value=0))
    return (matrix.div(sizes, axis=0) * 100).round(1)


def retention_at(users: pd.DataFrame, events: pd.DataFrame, week: int,
                 group: str | None = None) -> pd.Series:
    sessions = events[events["event_name"] == "session"].merge(
        users[["user_id", "cohort_week"] + ([group] if group else [])], on="user_id")
    sessions["week_index"] = ((sessions["event_ts"] - sessions["cohort_week"]).dt.days // 7)
    active = sessions[sessions["week_index"] == week].drop_duplicates("user_id")
    if group:
        return (active.groupby(group)["user_id"].nunique()
                / users.groupby(group)["user_id"].nunique() * 100)
    return pd.Series({"all": active["user_id"].nunique() / len(users) * 100})


# --------------------------------------------------------------------- charts
def chart_funnel(counts: pd.Series, step_conv: pd.Series) -> None:
    fig, ax = plt.subplots(figsize=(9, 4.6))
    values = counts.values
    bars = ax.barh([LABELS[s] for s in FUNNEL][::-1], values[::-1],
                   color=[TEAL if i == 0 else NAVY for i in range(len(FUNNEL))][::-1],
                   height=0.62)
    for bar, v in zip(bars, values[::-1]):
        ax.text(bar.get_width() + max(values) * 0.012, bar.get_y() + bar.get_height() / 2,
                f"{v:,}  ({v / values[0]:.1%} of sign-ups)", va="center", fontsize=9)
    ax.set_xlim(0, max(values) * 1.34)
    ax.set_xlabel("Users reaching step")
    ax.set_title("Activation funnel — where users drop off", fontsize=13, weight="bold", loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(f"{OUT}/funnel.png", dpi=200); fig.savefig(f"{OUT}/funnel.svg"); plt.close(fig)


def chart_cohort(matrix: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(9.5, 5.6))
    data = matrix.values
    im = ax.imshow(data, cmap="YlGnBu", vmin=0, vmax=100, aspect="auto")
    ax.set_xticks(range(data.shape[1]), [f"W{k}" for k in matrix.columns])
    ax.set_yticks(range(len(matrix)), [d.strftime("%d %b") for d in matrix.index])
    ax.set_xlabel("Weeks since sign-up week"); ax.set_ylabel("Sign-up cohort (week of)")
    ax.set_title("Weekly cohort retention (% active)", fontsize=13, weight="bold", loc="left")
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            ax.text(j, i, f"{data[i, j]:.0f}", ha="center", va="center", fontsize=7.5,
                    color="white" if data[i, j] > 55 else NAVY)
    fig.colorbar(im, ax=ax, shrink=0.9, label="% of cohort active")
    fig.tight_layout(); fig.savefig(f"{OUT}/cohort_retention.png", dpi=200); fig.savefig(f"{OUT}/cohort_retention.svg"); plt.close(fig)


def chart_channels(quality: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(9, 5.2))
    sizes = quality["signups"] / quality["signups"].max() * 900
    ax.scatter(quality["activation_rate_pct"], quality["retention_w4_pct"],
               s=sizes, color=TEAL, alpha=0.65, edgecolor=NAVY)
    for _, r in quality.iterrows():
        ax.annotate(r["channel"], (r["activation_rate_pct"], r["retention_w4_pct"]),
                    fontsize=9, xytext=(6, 6), textcoords="offset points")
    ax.axvline(quality["activation_rate_pct"].median(), color=GREY, ls="--", lw=1)
    ax.axhline(quality["retention_w4_pct"].median(), color=GREY, ls="--", lw=1)
    ax.set_xlabel("Activation rate — published within 7 days (%)")
    ax.set_ylabel("Week-4 retention (%)")
    ax.set_title("Channel quality: activation vs retention (bubble = sign-up volume)",
                 fontsize=12.5, weight="bold", loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(f"{OUT}/channel_quality.png", dpi=200); fig.savefig(f"{OUT}/channel_quality.svg"); plt.close(fig)


def chart_weekly(users: pd.DataFrame, events: pd.DataFrame) -> None:
    signups = users.groupby("cohort_week")["user_id"].nunique()
    sessions = events[events["event_name"] == "session"].copy()
    sessions["week"] = sessions["event_ts"] - pd.to_timedelta(
        sessions["event_ts"].dt.weekday, unit="D")
    sessions["week"] = sessions["week"].dt.normalize()
    wau = sessions.groupby("week")["user_id"].nunique()
    wau = wau[wau.index <= signups.index.max()]  # chart the sign-up window only
    fig, ax = plt.subplots(figsize=(9.5, 4.6))
    ax.bar(signups.index, signups.values, width=5, color=AMBER, alpha=0.85, label="New sign-ups")
    ax2 = ax.twinx()
    ax2.plot(wau.index, wau.values, color=NAVY, lw=2.4, marker="o", ms=3.5,
             label="Weekly active users")
    ax.set_ylabel("New sign-ups / week"); ax2.set_ylabel("Weekly active users")
    ax.set_title("Growth: weekly sign-ups vs weekly active users", fontsize=13,
                 weight="bold", loc="left")
    ax.spines[["top"]].set_visible(False); ax2.spines[["top"]].set_visible(False)
    h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, frameon=False, loc="upper left")
    fig.autofmt_xdate(rotation=30); fig.tight_layout()
    fig.savefig(f"{OUT}/weekly_growth.png", dpi=200); fig.savefig(f"{OUT}/weekly_growth.svg"); plt.close(fig)
    return pd.DataFrame({"new_signups": signups}).join(
        wau.rename("weekly_active_users"), how="outer")


# ----------------------------------------------------------------------- main
def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    users, events, con = load()

    # Core metrics also computed in SQL (sql/metrics.sql) — cross-checked here.
    sql = open("sql/metrics.sql").read()
    for stmt in [s.strip() for s in sql.split(";") if s.strip() and "SELECT" in s.upper()]:
        pd.read_sql(stmt, con)  # raises if any query is broken

    counts, step_conv = funnel_table(events, users)
    counts = counts.iloc[0]; step_conv = step_conv.iloc[0]
    funnel_df = pd.DataFrame({
        "step": [LABELS[s] for s in FUNNEL], "users": counts.values,
        "pct_of_signups": (counts.values / counts.values[0] * 100).round(1),
        "step_conversion_pct": step_conv.values.round(1)})
    funnel_df.to_csv(f"{OUT}/funnel_overall.csv", index=False)

    ch_counts, ch_conv = funnel_table(events, users, "channel")
    ch_funnel = ch_counts.copy()
    for s in FUNNEL[1:]:
        ch_funnel[f"{s}_step_pct"] = ch_conv[s].round(1)
    ch_funnel.to_csv(f"{OUT}/funnel_by_channel.csv")

    dev_counts, dev_conv = funnel_table(events, users, "device")
    dev_conv.round(1).to_csv(f"{OUT}/funnel_step_conversion_by_device.csv")

    matrix = cohort_retention(users, events)
    matrix.index = matrix.index.date
    matrix.to_csv(f"{OUT}/cohort_retention.csv")

    quality = pd.DataFrame({
        "signups": users.groupby("channel")["user_id"].nunique(),
        "activation_rate_pct": users.groupby("channel")["activated"].mean() * 100,
        "published_pct": ch_counts["portfolio_published"] / ch_counts["sign_up"] * 100,
        "converted_pct": ch_counts["converted"] / ch_counts["sign_up"] * 100,
        "retention_w1_pct": retention_at(users, events, 1, "channel"),
        "retention_w4_pct": retention_at(users, events, 4, "channel"),
        "retention_w8_pct": retention_at(users, events, 8, "channel"),
    }).round(1).reset_index()
    quality = quality.sort_values("activation_rate_pct", ascending=False)
    quality.to_csv(f"{OUT}/channel_quality.csv", index=False)

    act = users.copy(); act["group"] = np.where(act["activated"], "Activated", "Not activated")
    retention_by_activation = pd.DataFrame({
        f"retention_w{k}_pct": retention_at(act, events, k, "group") for k in (1, 4, 8)
    }).round(1)
    retention_by_activation.to_csv(f"{OUT}/retention_by_activation.csv")

    weekly = chart_weekly(users, events)
    weekly.to_csv(f"{OUT}/weekly_signups_and_wau.csv")

    chart_funnel(counts, step_conv)
    chart_cohort(cohort_retention(users, events))
    chart_channels(quality)

    published = users.dropna(subset=["published_ts"])
    headline = {
        "users": int(len(users)), "events": int(len(events)),
        "activation_rate_pct": round(users["activated"].mean() * 100, 1),
        "published_pct": round(len(published) / len(users) * 100, 1),
        "converted_pct_of_signups": round(counts["converted"] / counts["sign_up"] * 100, 1),
        "median_hours_to_publish": round(
            (published["published_ts"] - published["signup_ts"]).dt.total_seconds().median() / 3600, 1),
        "biggest_dropoff_step": funnel_df.loc[funnel_df["step_conversion_pct"].idxmin(), "step"],
        "biggest_dropoff_step_conversion_pct": float(funnel_df["step_conversion_pct"].min()),
        "retention_w1_pct": round(retention_at(users, events, 1)["all"], 1),
        "retention_w4_pct": round(retention_at(users, events, 4)["all"], 1),
        "retention_w8_pct": round(retention_at(users, events, 8)["all"], 1),
    }
    with open(f"{OUT}/headline_metrics.json", "w") as f:
        json.dump(headline, f, indent=2)
    print(json.dumps(headline, indent=2))
    print("\nFunnel\n", funnel_df.to_string(index=False))
    print("\nChannel quality\n", quality.to_string(index=False))
    print("\nRetention by activation\n", retention_by_activation.to_string())


if __name__ == "__main__":
    main()
