"""Self-learning Cash Flow app — ChinaTown & Nani.

Run locally:  streamlit run app.py
"""
from __future__ import annotations

import streamlit as st

from cashflow import config as C
from cashflow import parser as P
from cashflow import report as R
from cashflow import ui_report as UR
from cashflow import ui_review as UV
from cashflow.classifier import STARTER_RULES, STARTER_VERSION, classify
from cashflow.excel_export import report_xlsx
from cashflow.rules_store import DropboxSync, GitHubSync, RulesStore
from cashflow.theme import heading, inject_css, logo_data_uri, masthead, scroll_to_top, sidebar_card

st.set_page_config(page_title="Cash Flow · ChinaTown & Nani", page_icon="💸", layout="wide",
                   initial_sidebar_state="auto")

NAV_LABELS = {"report": "📊 Դրամական հոսքեր", "review": "✅ Ստուգում և Հաստատում", "rules": "📚 Կանոնների բազա"}


def _secrets() -> dict:
    try:
        return {k: str(v) for k, v in st.secrets.items() if not isinstance(v, dict)}
    except Exception:  # no secrets.toml
        return {}


SECRETS = _secrets()


# ---------------------------------------------------------------------------
# Data & rulebook
# ---------------------------------------------------------------------------
@st.cache_data(ttl=C.CACHE_TTL_SECONDS, show_spinner="Տվյալները բեռնվում են…")
def get_data(url: str, upload: bytes | None, upload_name: str) -> P.CashFlowData:
    return P.load(url, upload, upload_name)


@st.cache_resource(show_spinner=False)
def get_store() -> RulesStore:
    # GitHub first (primary durable copy), Dropbox second; both optional, both kept in step.
    store = RulesStore(syncs=[GitHubSync(SECRETS), DropboxSync(SECRETS)])
    store.seed_starters(STARTER_RULES, version=STARTER_VERSION)
    return store


def refresh_data() -> None:
    st.cache_data.clear()
    st.session_state.pop("_classified", None)


if st.query_params.get("refresh") == "1":
    refresh_data()
    del st.query_params["refresh"]

store = get_store()
upload = st.session_state.get("cf_upload")
data = get_data(P.normalize_url(SECRETS.get("CASHFLOW_URL", C.CASHFLOW_URL)),
                upload.getvalue() if upload is not None else None, upload.name if upload is not None else "")

data_id = (data.loaded_at, tuple(data.sources), len(data.txns))
cached = st.session_state.get("_classified")
if not cached or cached[0] != data_id or cached[1] != store.version:
    cdf = classify(data.txns, store.rules, store.overrides)
    st.session_state["_classified"] = (data_id, store.version, cdf)
else:
    cdf = cached[2]

# ---------------------------------------------------------------------------
# Sidebar · 1. Brand
# ---------------------------------------------------------------------------
brand_options = data.brands()
if len(brand_options) > 1:
    brand_options.append(C.BRAND_ALL)
if not brand_options:
    brand_options = [C.BRAND_CHINA]
if st.session_state.get("brand") not in brand_options:
    st.session_state["brand"] = brand_options[0]

with sidebar_card(1, "Բրենդ", "Brand"):
    logos = "".join(f'<img src="{logo_data_uri(C.BRANDS[b]["logo"])}" title="{C.BRANDS[b]["label_en"]}"/>'
                    for b in (C.BRAND_CHINA, C.BRAND_NANI) if b in brand_options)
    st.markdown(f'<div class="sb-logo-row">{logos}</div>', unsafe_allow_html=True)
    brand = st.segmented_control("Բրենդ", brand_options, key="brand", label_visibility="collapsed",
                                 format_func=lambda b: C.BRANDS[b]["label"]) or brand_options[0]
inject_css(brand)

# 2. Period
periods_all = data.periods(brand)
with sidebar_card(2, "Ժամանակաշրջան", "Period"):
    if not periods_all:
        st.caption("Ժամանակաշրջաններ չկան")
        periods: list[str] = []
    else:
        mode = st.segmented_control("Ռեժիմ", ["single", "range"], default="single", key="period_mode",
                                    format_func={"single": "Մեկ ամիս", "range": "Միջակայք"}.get,
                                    label_visibility="collapsed") or "single"
        if mode == "single":
            if st.session_state.get("period_one") not in periods_all:
                st.session_state["period_one"] = periods_all[-1]
            one = st.selectbox("Ամիս", periods_all, key="period_one", format_func=P.period_label)
            periods = [one]
        else:
            if st.session_state.get("period_from") not in periods_all:
                st.session_state["period_from"] = periods_all[0]
            if st.session_state.get("period_to") not in periods_all:
                st.session_state["period_to"] = periods_all[-1]
            a = st.selectbox("Սկիզբ", periods_all, key="period_from", format_func=P.period_label)
            b = st.selectbox("Ավարտ", periods_all, key="period_to", format_func=P.period_label)
            lo, hi = min(a, b), max(a, b)
            periods = [p for p in periods_all if lo <= p <= hi]

# 3. Data source
with sidebar_card(3, "Տվյալներ", "Data"):
    st.file_uploader("Վերբեռնել .xlsx (թեստի համար)", type=["xlsx"], key="cf_upload",
                     help="Եթե ֆայլ վերբեռնեք, այն կօգտագործվի Dropbox-ի փոխարեն")
    st.button("↻ Թարմացնել տվյալները", width="stretch", on_click=refresh_data, key="sb_refresh")
    for s in data.sources:
        st.caption("📁 " + s)
    st.caption(f"Թարմացվել է՝ {data.loaded_at or '—'} · քեշ՝ {C.CACHE_TTL_SECONDS // 60} րոպե")
    ok_sheets = [s for s in data.sheets if s["status"] == "ok"]
    with st.expander(f"📑 Թերթեր ({len(ok_sheets)}/{len(data.sheets)})"):
        for s in data.sheets:
            if s["status"] == "ok":
                icon = "🏦" if s["source"] == "bank" else "💵"
                st.caption(f"{icon} **{s['sheet']}** · {C.BRANDS[s['brand']]['label']} · {P.period_label(s['period'])} · "
                           f"{s['account']} · {s['rows']} տող")
            else:
                st.caption(f"⏭ {s['sheet']} — {s['reason']}")
    for msg in data.issues:
        st.caption("⚠️ " + msg)

# ---------------------------------------------------------------------------
# Empty state
# ---------------------------------------------------------------------------
if data.txns.empty and data.balances.empty:
    masthead(brand, "Դրամական հոսքերի հաշվետվություն", [])
    st.error("Տվյալներ չեն գտնվել։ Ստուգեք Dropbox հղումը (CASHFLOW_URL), վերբեռնեք .xlsx ֆայլը կողային վահանակում, "
             "կամ դրեք ֆայլը `data/Cash-Flow-Ch-N.xlsx` հասցեով։")
    for msg in data.issues:
        st.caption(msg)
    st.stop()

rep = R.build(cdf, data.balances, brand, periods)
approved = store.approval_for(brand, periods)

# ---------------------------------------------------------------------------
# Header & navigation
# ---------------------------------------------------------------------------
chips = [f"📅 {R.periods_label(periods)}", "✅ Հաստատված" if approved else "", f"⟳ {data.loaded_at}"]
masthead(brand, "Դրամական հոսքերի հաշվետվություն", chips)

if st.session_state.get("nav") not in NAV_LABELS:
    st.session_state["nav"] = "report"
n_unc = rep.n_unclassified
nav = st.segmented_control(
    "Էջ", list(NAV_LABELS), key="nav", label_visibility="collapsed",
    format_func=lambda k: NAV_LABELS[k] + (f" ({n_unc})" if k == "review" and n_unc else "")) or "report"
scroll_to_top()

if nav == "report":
    UR.kpis(rep)
    top_l, top_r = st.columns([3, 1], vertical_alignment="bottom")
    with top_l:
        heading("Դրամական հոսքերի հաշվետվություն", "սեղմեք խմբի տողին՝ գործարքները բացելու/փակելու համար")
    with top_r:
        fname = f"CashFlow_{C.BRANDS[brand]['label_en'].replace(' ', '').replace('+', '_')}_{'_'.join(periods)}.xlsx"
        st.download_button("⬇️ Ներբեռնել Excel", report_xlsx(rep), file_name=fname, width="stretch",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    UR.statement(rep)
    heading("Հաշիվների ամփոփում", "բոլոր բանկային հաշիվները և դրամարկղը առանձին")
    UR.accounts_table(rep)
    st.caption("Սկզբնական + Մուտքեր − Ելքեր ± Ներքին տեղաշարժեր = Վերջնական մնացորդ։ Բանկ սյունակը ներառում է բրենդի "
               "բոլոր բանկային հաշիվները ընտրված ժամանակաշրջանում։")
elif nav == "review":
    UV.render_review(store, rep, cdf)
else:
    UV.render_rulebook(store, cdf)
