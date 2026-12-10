"""QUANT90 PRO dashboard (Streamlit). Historical research data only; nothing here is live.

Run:  streamlit run dashboard/app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quant90.core.ledger import verify_chain  # noqa: E402
from quant90.mcp_server import tools as T  # noqa: E402
from quant90.storage.db import get_engine, init_db, session_factory  # noqa: E402

st.set_page_config(page_title="QUANT90 GLOBAL", layout="wide")

# Fixed entity -> colour mapping (validated dark-mode categorical steps; colour follows the entity)
COLORS = {"market_close": "#338ced", "market_pre": "#9887ef", "dixon_coles": "#e76624", "poisson": "#00a888",
          "elo_logit": "#d28e05", "base_rates": "#e24d8b", "home": "#338ced", "draw": "#9c9c9c", "away": "#e76624"}
SURFACE, TEXT2 = "#191919", "#9c9c9c"
COMPS = {"E0": "Premier League", "SP1": "La Liga", "D1": "Bundesliga", "I1": "Serie A", "F1": "Ligue 1",
         "UCL": "Champions League"}


@st.cache_resource
def Session():
    e = get_engine()
    init_db(e)
    return session_factory(e)


def call(fn, *a, **k):
    with Session()() as s:
        return fn(s, *a, **k)


@st.cache_data(ttl=600)
def cached(name, *a, **k):
    return call(getattr(T, name), *a, **k)


def fig_style(fig, title, height=340):
    fig.update_layout(template="plotly_dark", paper_bgcolor=SURFACE, plot_bgcolor=SURFACE, height=height,
                      title=dict(text=title, font=dict(size=14)), margin=dict(l=40, r=20, t=50, b=40),
                      legend=dict(orientation="h", y=-0.2), hovermode="closest")
    fig.update_xaxes(gridcolor="#2a2a2a", zeroline=False)
    fig.update_yaxes(gridcolor="#2a2a2a", zeroline=False)
    return fig


def sources_caption(env):
    srcs = ", ".join(s["provider"] for s in env.get("sources", [])) or "none"
    st.caption(f"Sources: {srcs} · generated {env['generated_at'][:19]} UTC · freshness: historical · "
               f"validation: {env['validation']['status']}")
    for e in env.get("errors", []):
        st.warning(e)


st.markdown(
    "<div style='background:#2b2210;border:1px solid #d28e05;padding:8px 12px;border-radius:6px;color:#efefef'>"
    "<b>Research and paper-testing only.</b> No bookmaker accounts, no wagers, no real money. "
    "<b>No live data source is connected</b>: results are historical or delayed, fixtures come from scheduled polling.</div>", unsafe_allow_html=True)

PAGES = ["Global Event Center", "Scores & Fixtures", "Event Intelligence", "Market Analysis", "Statistical Research",
         "Research Laboratory", "Automation Control Center", "Coverage Matrix", "Match center", "Teams & H2H",
         "Probability comparison", "Model performance", "Historical replay", "Football coverage detail", "Prediction history"]
page = st.sidebar.radio("Page", PAGES)
st.sidebar.caption("Competitions: " + ", ".join(f"{k} = {v}" for k, v in COMPS.items()))


def fixture_picker(key, default_comp="E0"):
    c1, c2, c3 = st.columns(3)
    comp = c1.selectbox("Competition", list(COMPS), index=list(COMPS).index(default_comp), key=f"{key}c",
                        format_func=lambda c: COMPS[c])
    cov = cached("get_coverage", comp, True)["data"]["rows"]
    seasons = sorted({r["season"] for r in cov}, reverse=True)
    season = c2.selectbox("Season", seasons, key=f"{key}s")
    team = c3.text_input("Team (optional)", key=f"{key}t")
    env = cached("get_fixtures", comp, season, team or None, None, None, 500)
    fx = pd.DataFrame(env["data"]["fixtures"]) if env["data"] else pd.DataFrame()
    return env, fx


def outcome_bar(probs: dict, title):
    fig = go.Figure()
    for name, p in probs.items():
        fig.add_bar(name=name, x=["home", "draw", "away"], y=[p[0], p[1], p[2]], marker_color=COLORS.get(name, "#9c9c9c"),
                    hovertemplate=f"{name}<br>%{{x}}: %{{y:.1%}}<extra></extra>")
    fig.update_layout(barmode="group", bargap=0.3, bargroupgap=0.08)
    fig.update_yaxes(tickformat=".0%")
    return fig_style(fig, title)


SPORTS = {"american_football": "NFL", "motorsport": "Formula 1", "baseball": "MLB", "basketball": "NBA (history)",
          "football": "International football"}


def freshness_badge(status: str) -> str:
    return "SCHEDULED · not live" if status == "scheduled" else "HISTORICAL"


# ---------------------------------------------------------------------------------------------- pages
if page == "Global Event Center":
    st.header("Global Event Center")
    c1, c2 = st.columns(2)
    day = c1.date_input("Date", value=pd.Timestamp.now("UTC").date())
    days = c2.slider("Upcoming window (days)", 1, 30, 7)
    env = call(T.events_on_date, day.isoformat())
    ev = pd.DataFrame(env["data"]["events"])
    st.subheader(f"Events on {day:%Y-%m-%d}: {env['data']['count']}")
    if ev.empty:
        st.info("No stored events on this date. That can mean no fixtures, or that no source covering it is connected.")
    else:
        st.dataframe(ev[["sport", "competition", "start_local", "start_tz", "home", "away", "home_score", "away_score",
                         "status", "source", "retrieved_at"]], hide_index=True, width="stretch")
    up = pd.DataFrame(call(T.upcoming_fixtures, None, None, days)["data"]["events"])
    st.subheader(f"Next {days} days")
    if not up.empty:
        cnt = up.groupby(["sport", "competition"]).size().reset_index(name="scheduled")
        st.dataframe(cnt, hide_index=True, width="stretch")
        st.dataframe(up[["date", "start_local", "start_tz", "sport", "competition", "home", "away", "status", "source"]],
                     hide_index=True, width="stretch", height=380)
    rep = call(T.daily_report, day.isoformat())["data"]
    if rep["providers_needing_attention"]:
        st.warning("Sources needing attention: " + ", ".join(p["source"] + " (" + p["state"] + ")"
                                                           for p in rep["providers_needing_attention"]))
    st.caption("Status 'result_pending' = the date has passed but the source has not published a score yet. "
               "Nothing on this page is live.")
    sources_caption(env)

elif page == "Event Intelligence":
    st.header("Event Intelligence")
    c1, c2, c3 = st.columns(3)
    ov = pd.DataFrame(cached("sports_overview")["data"]["rows"])
    sport = c1.selectbox("Sport", sorted(ov.sport.unique()))
    comp = c2.selectbox("Competition", sorted(ov[ov.sport == sport].competition.unique()))
    status = c3.selectbox("Status", ["completed", "scheduled", "result_pending", "postponed", "cancelled", "incomplete"])
    evs = call(T.get_sport_events, sport, comp, None, None, status, None, None, 300)["data"]["events"]
    if not evs:
        st.info("No events with this status.")
    else:
        label = {e["event_id"]: f"{e['date']} {e['home'] or e['name']} v {e['away'] or ''} ({e['status']})" for e in evs}
        eid = st.selectbox("Event", list(label), format_func=label.get)
        env = call(T.sport_event_detail, eid)
        d = env["data"]
        st.subheader(f"{d['home'] or d['name']} {'' if d['home_score'] is None else int(d['home_score'])} - "
                     f"{'' if d['away_score'] is None else int(d['away_score'])} {d['away'] or ''}")
        st.caption(f"{d['competition']} · {d['season']} · {d['stage'] or ''} · {d['date']} {d['start_local'] or ''} "
                   f"{d['start_tz'] or ''} · status {d['status']} · retrieved {d['retrieved_at'][:16]} UTC")
        if d["periods"]:
            st.dataframe(pd.DataFrame(d["periods"]), hide_index=True)
        if d["stats"]:
            stt = pd.DataFrame(d["stats"]).pivot_table(index="stat", columns="entity", values="value", aggfunc="first")
            st.dataframe(stt, width="stretch")
        if d["results"]:
            st.dataframe(pd.DataFrame(d["results"]), hide_index=True, width="stretch")
        if d["lines"]:
            st.dataframe(pd.DataFrame(d["lines"]), hide_index=True, width="stretch")
            if d["market_fair_probs"]:
                st.write("Market fair probabilities (closing, power de-vig):", d["market_fair_probs"])
        if d["odds_snapshots"]:
            st.write({k: v for k, v in d["odds_snapshots"].items() if k != "latest"})
        if d["third_party_forecasts"]:
            st.dataframe(pd.DataFrame(d["third_party_forecasts"]), hide_index=True)
        st.caption("Betting splits: missing (no licensed source). " + ("Detail: " + str(d["detail"]) if d["detail"] else ""))
        sources_caption(env)

elif page == "Statistical Research":
    st.header("Statistical Research: sport-specific models")
    name = st.selectbox("Model", list(T.SPORT_MODELS), format_func=T.SPORT_MODELS.get)
    if st.button("Run walk-forward evaluation"):
        env = call(T.run_sport_model, name)
        r = env["data"] or {}
        if env["errors"]:
            st.error(env["errors"])
        else:
            st.write({k: v for k, v in r.items() if k not in ("models",) and not k.endswith(("_reference",))
                      and not isinstance(v, dict)})
            st.dataframe(pd.DataFrame(r["models"]).T, width="stretch")
            for k, v in r.items():
                if isinstance(v, dict) and "ci" in v:
                    st.write(f"**{k}**: log-loss diff {v['log_loss_diff']:+.4f}, 95% CI "
                             f"[{v['ci'][0]:+.4f}, {v['ci'][1]:+.4f}] {('— ' + v['verdict']) if 'verdict' in v else ''}")
            st.caption(r.get("uncertainty", ""))
    st.caption("Features use only games completed before each prediction; models are refitted on earlier seasons only.")

elif page == "Automation Control Center":
    st.header("Automation Control Center")
    st.info("Collection is scheduled polling (GitHub Actions every 6 hours, or `quant90 collect --loop` on an always-on "
            "machine). It is not continuous real-time monitoring.")
    from quant90.ingest.global_ingest import source_catalogue
    cat = pd.DataFrame(source_catalogue())
    ps = call(T.get_provider_status)
    p = pd.DataFrame(ps["data"]["providers"])
    m = cat.merge(p[["source", "state", "last_success", "consecutive_failures", "last_error"]], on="source", how="left")
    m["state"] = m["state"].fillna("never_run_here")
    st.dataframe(m[["source", "name", "latency", "min_interval_minutes", "cost", "state", "last_success",
                    "consecutive_failures", "last_error"]], hide_index=True, width="stretch")
    st.write("Reconciliation log by kind:", ps["data"]["issue_counts"] or "no entries")
    if ps["data"]["open_issues"]:
        st.dataframe(pd.DataFrame(ps["data"]["open_issues"]), hide_index=True, width="stretch")
    with Session()() as s:
        from quant90.storage.db import IngestRun
        from sqlalchemy import select as _sel
        runs = s.execute(_sel(IngestRun).order_by(IngestRun.started_at.desc()).limit(40)).scalars().all()
        st.subheader("Recent runs")
        st.dataframe(pd.DataFrame([{"source": r.source_id, "started": r.started_at, "status": r.status,
                                    "rows_in": r.rows_in, "rows_written": r.rows_written,
                                    "error": (r.detail or {}).get("error")} for r in runs]), hide_index=True, width="stretch")
    st.caption("States compare the last successful run with each source's expected cadence. A failed source never "
               "overwrites stored data; the next run retries it.")

elif page == "Coverage Matrix":
    st.header("Coverage Matrix: every sport, competition and source")
    from quant90.ingest.global_ingest import source_catalogue
    ov = pd.DataFrame(cached("sports_overview")["data"]["rows"])
    cat = pd.DataFrame(source_catalogue()).rename(columns={"name": "source_name"})
    g = ov.pivot_table(index=["sport", "competition", "source"], columns="status", values="events", aggfunc="sum",
                       fill_value=0).reset_index()
    span = ov.groupby(["sport", "competition", "source"]).agg(first=("first", "min"), last=("last", "max")).reset_index()
    g = g.merge(span, on=["sport", "competition", "source"]).merge(
        cat[["source", "latency", "min_interval_minutes", "cost", "licence", "notes"]], on="source", how="left")
    g = g[g.groupby(["sport", "competition"])["source"].transform("size") > 0]
    big = g[(g.drop(columns=["sport", "competition", "source", "first", "last", "latency", "min_interval_minutes", "cost",
                             "licence", "notes"]).sum(axis=1) >= 20)]
    st.dataframe(big, hide_index=True, width="stretch", height=520)
    st.caption("Competitions with fewer than 20 stored events (mostly minor international tournaments) are hidden. "
               "Club football 2012/13-2025/26 from Football-Data.co.uk is in the 'Football coverage detail' page.")
    st.subheader("Not covered")
    st.table(pd.DataFrame([{"area": k, "reason": v} for k, v in T.NOT_COVERED.items()]))
    st.write("**Verified recurring cost: $0.** The Odds API free tier needs your own key; nothing is paid.")

elif page == "Scores & Fixtures":
    st.header("Scores & Fixtures")
    st.caption("Every row is labelled HISTORICAL (a final result) or SCHEDULED (a fixture from a refreshed file). "
               "Nothing on this page is live.")
    ov = cached("sports_overview")
    od = pd.DataFrame(ov["data"]["rows"])
    if od.empty:
        st.info("No multi-sport data yet. Run `quant90 sync`.")
    else:
        summ = od.groupby(["sport", "competition", "source"]).agg(events=("events", "sum"), first=("first", "min"),
                                                                  last=("last", "max"), retrieved=("retrieved_at", "max")).reset_index()
        big = summ[summ.events >= 50].sort_values("events", ascending=False)
        st.dataframe(big, hide_index=True, width="stretch", height=230)
        st.caption("Not covered (no licensed free source): " + "; ".join(f"{k}: {v}" for k, v in ov["data"]["not_covered"].items()))
        c1, c2, c3 = st.columns(3)
        sport = c1.selectbox("Sport", list(SPORTS), format_func=SPORTS.get)
        comps = sorted(od[od.sport == sport].groupby("competition").events.sum().sort_values(ascending=False).index[:40])
        default = {"american_football": "NFL", "motorsport": "Formula 1", "baseball": "MLB", "basketball": "NBA",
                   "football": "FIFA World Cup qualification"}.get(sport)
        comp = c2.selectbox("Competition", comps, index=comps.index(default) if default in comps else 0)
        view = c3.radio("Show", ["Upcoming", "Recent results"], horizontal=True)
        status = "scheduled" if view == "Upcoming" else "completed"
        ev = call(T.get_sport_events, sport, comp, None, None, status, None, None, 200)
        df = pd.DataFrame(ev["data"]["events"])
        if df.empty:
            st.info(f"No {status} {comp} events stored." + (" This dataset is frozen." if sport == "basketball" else ""))
        else:
            df["label"] = df.status.map(freshness_badge)
            cols = ["label", "date", "start_local", "start_tz", "stage", "name", "home", "home_score", "away_score", "away", "source"]
            st.dataframe(df[[c for c in cols if c in df]], hide_index=True, width="stretch", height=300)
            pick = st.selectbox("Event", df.event_id, format_func=dict(zip(
                df.event_id, df.date + "  " + df.home.fillna(df.name.fillna("")) + (" v " + df.away).fillna(""))).get)
            e_env = call(T.get_sport_event, pick)
            e = e_env["data"]
            st.markdown(f"**{freshness_badge(e['status'])}** · {e['competition']} {e['season']} · {e['date']}")
            if e["results"]:
                st.dataframe(pd.DataFrame(e["results"]), hide_index=True, width="stretch", height=300)
            if e["lines"]:
                st.markdown("**Lines**")
                st.dataframe(pd.DataFrame(e["lines"]), hide_index=True, width="stretch")
                if e["market_fair_probs"]:
                    st.write("Fair moneyline probabilities:", e["market_fair_probs"])
            if e["third_party_forecasts"]:
                st.write("Published forecast:", e["third_party_forecasts"])
            sources_caption(e_env)
        st.subheader("Model validation across sports")
        name = st.selectbox("Test", ["nfl_elo_vs_closing_line", "nba_elo_vs_538", "mlb_elo_calibration"])
        r = cached("evaluate_hypothesis", name)
        if r["data"]:
            d = r["data"]
            st.write({k: v for k, v in d.items() if k != "models"})
            st.dataframe(pd.DataFrame([{"model": k, **{x: round(v[x], 4) for x in ("log_loss", "brier", "ece")}}
                                       for k, v in d["models"].items()]), hide_index=True)
            fig = go.Figure()
            colors = {"p_elo": "#d28e05", "p_market": "#338ced", "p_538": "#9887ef"}
            fig.add_scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(color=TEXT2, dash="dot", width=1), name="perfect",
                            hoverinfo="skip")
            for k, v in d["models"].items():
                c = pd.DataFrame(v["calibration"])
                fig.add_scatter(x=c.mean_p, y=c.freq, mode="lines+markers", name=k, line=dict(width=2, color=colors.get(k)),
                                marker=dict(size=8), customdata=c.n,
                                hovertemplate=f"{k}<br>forecast %{{x:.2f}} → observed %{{y:.2f}} (n=%{{customdata}})<extra></extra>")
            fig.update_xaxes(title="forecast home-win probability", range=[0, 1])
            fig.update_yaxes(title="observed home-win rate", range=[0, 1])
            st.plotly_chart(fig_style(fig, "Calibration: forecast vs observed home-win rate (10 quantile bins)", 380), width="stretch")
        sources_caption(r)

elif page == "Match center":
    st.header("Historical match center")
    env, fx = fixture_picker("mc")
    sources_caption(env)
    if not fx.empty:
        fx["score"] = fx.fthg.astype("Int64").astype(str) + "-" + fx.ftag.astype("Int64").astype(str)
        st.dataframe(fx[["date", "kickoff_local", "stage", "home", "score", "away", "result_note", "source"]],
                     hide_index=True, width="stretch", height=280)
        label = fx.date + "  " + fx.home + " v " + fx.away
        pick = st.selectbox("Match", fx.fixture_id, format_func=dict(zip(fx.fixture_id, label)).get)
        m_env = call(T.get_match, pick)
        m = m_env["data"]
        st.subheader(f"{m['home']} {m['fthg']}-{m['ftag']} {m['away']}"
                     + (f"  (HT {m['hthg']}-{m['htag']})" if m["hthg"] is not None else ""))
        if m["result_note"]:
            st.caption(m["result_note"] + " · FT columns hold the 90-minute score")
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Team statistics**")
            if m["team_stats"]:
                st.dataframe(pd.DataFrame(m["team_stats"]).set_index("side").T.astype(str), width="stretch")
            else:
                st.info("No match statistics stored for this fixture.")
            st.markdown("**Betting splits**")
            st.info(f"{m['betting_splits']['status'].upper()}: {m['betting_splits']['note']}")
        with c2:
            st.markdown("**1X2 prices: fair probabilities (power de-vig)**")
            if m["market_1x2"]:
                st.dataframe(pd.DataFrame([{"bookmaker": d["bookmaker"], "phase": d["phase"], "overround": round(d["overround"], 4),
                                            **d["fair_probs_power"]} for d in m["market_1x2"]]), hide_index=True, width="stretch")
            else:
                st.info("No prices stored (UCL and pre-2012 fixtures have none).")
        if m["lineups"]:
            st.markdown("**Confirmed line-ups (StatsBomb open data)**")
            st.dataframe(pd.DataFrame(m["lineups"]), hide_index=True, width="stretch", height=240)
        sources_caption(m_env)

elif page == "Teams & H2H":
    st.header("Team statistics and head-to-head")
    c1, c2 = st.columns(2)
    team = c1.text_input("Team", "Arsenal")
    comp = c2.selectbox("Competition", [None, *COMPS], format_func=lambda c: "all" if c is None else COMPS[c])
    env = cached("get_team_stats", team, comp, None)
    if env["data"] and env["data"].get("by_season"):
        d = pd.DataFrame(env["data"]["by_season"])
        st.markdown(f"**{env['data']['team']}** · last 10: `{env['data']['last_10_form']}` · last match {env['data']['last_match_date']}")
        st.dataframe(d, hide_index=True, width="stretch")
        lg = d[d.competition != "UCL"]
        if len(lg) > 1:
            fig = go.Figure(go.Scatter(x=lg.season, y=lg.ppg, mode="lines+markers", line=dict(width=2, color=COLORS["home"]),
                                       marker=dict(size=8), hovertemplate="%{x}: %{y:.2f} points per game<extra></extra>"))
            st.plotly_chart(fig_style(fig, f"{env['data']['team']}: league points per game by season"), width="stretch")
    sources_caption(env)
    st.subheader("Head-to-head")
    other = st.text_input("Opponent", "Tottenham")
    h = cached("get_h2h", team, other, 30)
    if h["data"]:
        st.write(h["data"]["summary"])
        st.dataframe(pd.DataFrame(h["data"]["matches"])[["date", "competition", "home", "fthg", "ftag", "away"]], hide_index=True,
                     width="stretch")
        st.caption(h["data"]["caveat"])
    sources_caption(h)

elif page == "Market Analysis":
    st.header("Historical odds movements: pre-match snapshot to close")
    st.caption("Football-Data.co.uk records two price points per bookmaker, without capture times: a pre-match "
               "snapshot (usually Friday afternoon for weekend games) and a price collected close to kick-off. "
               "Intermediate movements are not available.")
    env, fx = fixture_picker("om")
    if not fx.empty:
        pick = st.selectbox("Match", fx.fixture_id, format_func=dict(zip(fx.fixture_id, fx.date + "  " + fx.home + " v " + fx.away)).get)
        mo = call(T.get_market_observations, pick)
        obs = pd.DataFrame(mo["data"]["observations"])
        if obs.empty:
            st.info("No prices stored for this fixture.")
        else:
            one = obs[obs.market_key == "FT:1X2"].pivot_table(index=["bookmaker", "selection"], columns="phase",
                                                              values="odds_decimal").reset_index()
            if {"pre_match_snapshot", "closing"} <= set(one.columns):
                one["move_%"] = (one.closing / one.pre_match_snapshot - 1) * 100
            st.dataframe(one.round(3), hide_index=True, width="stretch")
            st.dataframe(pd.DataFrame(mo["data"]["derived"]).drop(columns=["fair_probs_proportional"]), hide_index=True,
                         width="stretch")
        sources_caption(mo)
    st.subheader("Multi-bookmaker snapshots (The Odds API)")
    with Session()() as s:
        from sqlalchemy import func as _f, select as _sel
        from quant90.storage.db import SportEvent as _E, SportEventPrice as _P
        n = s.execute(_sel(_f.count(_P.id))).scalar()
        if not n:
            st.info("No snapshots stored. They appear once THE_ODDS_API_KEY is configured for the collector "
                    "(free tier, 500 credits/month). Nothing is estimated in the meantime.")
        else:
            evs = s.execute(_sel(_E.id, _E.event_date, _E.home, _E.away).join(_P, _P.event_id == _E.id).distinct()
                            .order_by(_E.event_date)).all()
            eid = st.selectbox("Event", [e[0] for e in evs], format_func={e[0]: f"{e[1]} {e[2]} v {e[3]}" for e in evs}.get)
            px = pd.DataFrame([{"bookmaker": p.bookmaker, "selection": p.selection, "odds": p.odds_decimal,
                                "captured_at": p.captured_at} for p in s.execute(
                _sel(_P).where(_P.event_id == eid, _P.market == "h2h")).scalars()])
            med = px.groupby(["captured_at", "selection"]).odds.median().reset_index()
            fig = go.Figure()
            for sel, col in (("home", COLORS["home"]), ("draw", COLORS["draw"]), ("away", COLORS["away"])):
                d = med[med.selection == sel]
                if not d.empty:
                    fig.add_trace(go.Scatter(x=d.captured_at, y=d.odds, name=sel, mode="lines+markers",
                                             line=dict(color=col, width=2), marker=dict(size=8)))
            st.plotly_chart(fig_style(fig, "Median decimal price by snapshot time (UTC)"), width="stretch")
            st.dataframe(px.sort_values("captured_at").tail(60), hide_index=True, width="stretch")
            st.caption("Each point is a poll by the collector, not a tick. Movement between polls is not observed.")

elif page == "Probability comparison":
    st.header("Model vs market probabilities")
    st.caption("The model is fitted only on matches before the cutoff date. Market = de-vigged Pinnacle prices for "
               "the stored fixture. Disagreement with the market is not evidence of value.")
    c1, c2, c3, c4 = st.columns(4)
    comp = c1.selectbox("Competition", ["E0", "SP1", "D1", "I1", "F1"], format_func=COMPS.get)
    home = c2.text_input("Home", "Arsenal")
    away = c3.text_input("Away", "Chelsea")
    as_of = c4.date_input("Cutoff (model sees matches before this)", pd.Timestamp("2024-03-01"))
    model = st.radio("Model", ["dixon_coles", "poisson"], horizontal=True)
    if st.button("Run model"):
        r = call(T.run_model, home, away, comp, str(as_of), model)
        if r["data"]:
            d = r["data"]
            p = d["probabilities"]
            probs = {model: [p["home"], p["draw"], p["away"]]}
            nf = d.get("next_stored_fixture")
            if nf:
                mk = call(T.get_market_observations, nf["fixture_id"], "FT:1X2")["data"]["derived"]
                for x in mk:
                    if x["bookmaker"] == "pinnacle":
                        key = "market_close" if x["phase"] == "closing" else "market_pre"
                        probs[key] = [x["fair_probs_power"][s] for s in "HDA"]
                st.markdown(f"Next stored meeting after the cutoff: **{nf['date']}**, result **{nf['result']}**.")
            st.plotly_chart(outcome_bar(probs, f"{d['home']} v {d['away']}: 1X2 probabilities"), width="stretch")
            st.json({k: v for k, v in d.items() if k != "probabilities"} | {"other_markets": {k: round(v, 4) for k, v in p.items()}})
        sources_caption(r)

elif page == "Model performance":
    st.header("Model performance (walk-forward backtest)")
    rep = cached("generate_report")
    if rep["data"] is None:
        st.info("No backtest stored. Run `quant90 backtest`.")
    else:
        ev = call(T.evaluate_hypothesis, "market_vs_models")["data"]
        rows = [{"period": per, "model": k, **v} for per, d in ev["vs_market"].items() for k, v in d.items()]
        df = pd.DataFrame(rows)
        fig = go.Figure()
        for k, g in df.groupby("model"):
            fig.add_scatter(x=g.log_loss_diff, y=g.period, mode="markers", name=k, marker=dict(size=10, color=COLORS.get(k)),
                            error_x=dict(type="data", symmetric=False, array=g.ci_high - g.log_loss_diff,
                                         arrayminus=g.log_loss_diff - g.ci_low, thickness=2),
                            hovertemplate=f"{k}<br>%{{y}}: %{{x:.4f}}<extra></extra>")
        fig.add_vline(x=0, line_color=TEXT2, line_dash="dot")
        st.plotly_chart(fig_style(fig, "Log loss minus Pinnacle closing log loss, 95% CI (right of 0 = worse than market)", 380),
                        width="stretch")
        st.markdown(rep["data"]["markdown"])

elif page == "Research Laboratory":
    st.header("Research Laboratory")
    st.caption("Pre-defined, reproducible tests on stored data. Paper testing only.")
    name = st.selectbox("Hypothesis", ["favourite_longshot", "home_advantage_by_season", "market_vs_models"])
    r = cached("evaluate_hypothesis", name)
    if r["data"]:
        st.markdown(f"**{r['data'].get('hypothesis', name)}**")
        if name == "favourite_longshot":
            b = pd.DataFrame(r["data"]["bands"])
            lo = b.roi_at_pinnacle_close - b.ci.str[0]
            hi = b.ci.str[1] - b.roi_at_pinnacle_close
            fig = go.Figure(go.Scatter(x=b.odds_band, y=b.roi_at_pinnacle_close, mode="markers",
                                       marker=dict(size=10, color=COLORS["home"]),
                                       error_y=dict(type="data", symmetric=False, array=hi, arrayminus=lo, thickness=2),
                                       customdata=b.n, hovertemplate="odds %{x}<br>ROI %{y:.1%}<br>n=%{customdata}<extra></extra>"))
            fig.add_hline(y=0, line_color=TEXT2, line_dash="dot")
            fig.update_yaxes(tickformat=".0%")
            st.plotly_chart(fig_style(fig, "Flat-stake return at the Pinnacle close by odds band, 95% CI"), width="stretch")
            st.dataframe(b, hide_index=True)
        elif name == "home_advantage_by_season":
            d = pd.DataFrame(r["data"]["rows"])
            d = d[d.season >= "2012/13"]
            fig = go.Figure()
            order = ["E0", "SP1", "D1", "I1", "F1"]
            cols = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b"]
            for c, col in zip(order, cols):
                g = d[d.comp == c]
                fig.add_scatter(x=g.season, y=g.home_win, name=COMPS[c], mode="lines+markers", line=dict(width=2, color=col),
                                marker=dict(size=8), hovertemplate=f"{COMPS[c]} %{{x}}: %{{y:.1%}}<extra></extra>")
            fig.update_yaxes(tickformat=".0%")
            st.plotly_chart(fig_style(fig, "Home-win share by league and season"), width="stretch")
            st.dataframe(d, hide_index=True)
        else:
            st.json(r["data"])
    sources_caption(r)
    bl = Path(__file__).resolve().parents[1] / "research" / "blacksmith" / "FINDINGS.md"
    if bl.exists():
        with st.expander("Blacksmith Bets claims: findings"):
            st.markdown(bl.read_text())

elif page == "Historical replay":
    st.markdown("<div style='background:#3a1515;border:1px solid #eb6263;padding:8px 12px;border-radius:6px'>"
                "<b>HISTORICAL REPLAY – NOT LIVE.</b> Past matches stepped through the stages the stored data "
                "supports. This demonstrates the live interface layout only.</div>", unsafe_allow_html=True)
    env, fx = fixture_picker("rp")
    if not fx.empty:
        days = sorted(fx.date.unique(), reverse=True)
        day = st.selectbox("Matchday", days)
        stage = st.select_slider("Replay stage", ["Pre-match (snapshot prices)", "Kick-off (closing prices)", "Half-time",
                                                  "Full-time"])
        sub = fx[fx.date == day]
        cards = []
        for r in sub.itertuples():
            m = call(T.get_match, r.fixture_id)["data"]
            pre = next((d for d in m["market_1x2"] if d["bookmaker"] == "pinnacle" and d["phase"] == "pre_match_snapshot"), None)
            close = next((d for d in m["market_1x2"] if d["bookmaker"] == "pinnacle" and d["phase"] == "closing"), None)
            px = pre if stage.startswith("Pre") else close
            score = {"Half-time": f"{m['hthg']}-{m['htag']}" if m["hthg"] is not None else "HT not recorded",
                     "Full-time": f"{m['fthg']}-{m['ftag']}"}.get(stage, "–")
            cards.append({"kick-off": r.kickoff_local, "home": r.home, "score": score, "away": r.away,
                          "status": {"Half-time": "HT", "Full-time": "FT"}.get(stage, "not started"),
                          "fair H": px["fair_probs_power"]["H"] if px and not stage.endswith("time") else None,
                          "fair D": px["fair_probs_power"]["D"] if px and not stage.endswith("time") else None,
                          "fair A": px["fair_probs_power"]["A"] if px and not stage.endswith("time") else None,
                          "splits": "missing"})
        st.dataframe(pd.DataFrame(cards), hide_index=True, width="stretch")
        st.caption("Minute-by-minute events are not stored, so the replay has four stages. Prices: Pinnacle, de-vigged.")
    sources_caption(env)

elif page == "Football coverage detail":
    st.header("Data coverage and source health")
    st.info("Historical availability is shown separately from live availability. No live source is active.")
    cov = cached("get_coverage", None, False)
    st.dataframe(pd.DataFrame(cov["data"]["rows"]).set_index("comp").T, width="stretch", height=560)
    comp = st.selectbox("Per-season detail", list(COMPS), format_func=COMPS.get)
    st.dataframe(pd.DataFrame(cached("get_coverage", comp, True)["data"]["rows"]), hide_index=True, width="stretch")
    st.subheader("Sources")
    st.dataframe(pd.DataFrame(call(T.check_source_health, False)["data"]["sources"]), hide_index=True, width="stretch")

elif page == "Prediction history":
    st.header("Prediction ledger (append-only, hash-chained)")
    c1, c2 = st.columns(2)
    model = c1.selectbox("Model", [None, "dixon_coles", "poisson", "elo_logit", "base_rates", "market_close", "market_pre"])
    n = c2.number_input("Rows", 10, 1000, 100)
    ph = call(T.get_prediction_history, None, model, int(n))
    st.dataframe(pd.DataFrame(ph["data"]["predictions"]), hide_index=True, width="stretch")
    if st.button("Verify hash chain"):
        with Session()() as s:
            ok, rows, bad = verify_chain(s)
        (st.success if ok else st.error)(f"chain {'intact' if ok else 'BROKEN at seq ' + str(bad)} · {rows} rows checked")
