"""Shared design system — identical to the P&L dashboard (palettes, hidden Streamlit chrome,
numbered sidebar pill cards, KPI cards, clickable cards) plus the cash-flow table styles."""
from __future__ import annotations

import base64
import html
import time
from contextlib import contextmanager
from functools import lru_cache

import streamlit as st
import streamlit.components.v1 as components

from . import config as C


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------
def fmt_amd(x, sign: bool = False, dash_zero: bool = False) -> str:
    if x is None:
        return "—"
    if dash_zero and abs(x) < 0.5:
        return "—"
    s = f"{abs(x):,.0f}"
    if x < -0.5:
        s = "−" + s
    elif sign and x > 0.5:
        s = "+" + s
    return f"{s} ֏"


def fmt_short(x) -> str:
    if x is None:
        return "—"
    a = abs(x)
    sgn = "−" if x < 0 else ""
    if a >= 1e9:
        return f"{sgn}{a / 1e9:.2f} մլրդ ֏"
    if a >= 1e6:
        return f"{sgn}{a / 1e6:.1f} մլն ֏"
    if a >= 1e3:
        return f"{sgn}{a / 1e3:.0f} հզր ֏"
    return f"{sgn}{a:,.0f} ֏"


def esc(s) -> str:
    return html.escape("" if s is None else str(s))


# ---------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------
HIDE_CSS = """
html, body, [data-testid="stAppViewContainer"], .main {
    overflow-x: hidden !important;
    max-width: 100vw !important;
}
#MainMenu {visibility: hidden;}
footer {visibility: hidden;}
header {visibility: hidden;}
[data-testid="stHeader"] {display: none !important;}
[data-testid="stToolbar"] {display: none !important;}
.viewerBadge_container__1s52n, .stAppViewerFooter {display: none !important;}
#MainMenu, footer, [data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stStatusWidget"], .stAppDeployButton, [data-testid="stAppDeployButton"],
[data-testid="manage-app-button"], .viewerBadge_container__1s52n, .viewerBadge_link__qRIco,
.stAppViewerFooter, div[class*="viewerBadge"], a[class*="viewerBadge"], div[class*="StatusWidget"],
div[class*="_profileContainer"], div[class*="_profilePreview"], a[href*="streamlit.io/cloud"],
iframe[title="streamlit_app_badge"] {
    display: none !important;
    visibility: hidden !important;
    pointer-events: none !important;
}
div[class*="stAppToolbar"],
div[data-testid="stDecoration"],
[data-testid="stStatusWidget"] {
    display: none !important;
}
.block-container {
    padding-left: 1rem !important;
    padding-right: 1rem !important;
    padding-top: 1.25rem !important;
    padding-bottom: 5rem !important;
}
@media (max-width: 768px) {
    .block-container {
        padding-left: 0.65rem !important;
        padding-right: 0.65rem !important;
    }
}
"""


def inject_css(brand: str) -> None:
    b = C.BRANDS[brand]
    css = f"""

:root {{
  --brand: {b['primary']}; --brand-dark: {b['primary_dark']}; --soft: {b['soft']};
  --bg: {b['bg']}; --accent2: {b['accent2']};
  --good: {C.POSITIVE}; --bad: {C.NEGATIVE}; --muted: {C.MUTED}; --ink: {C.TEXT};
  --card: #FFFFFF; --line: #E8EAF0; --radius: 16px;
}}
{HIDE_CSS}
[data-testid="stAppViewContainer"] {{ background: var(--bg); }}
[data-testid="stSidebar"] {{ background: #FFFFFF; border-right: 1px solid var(--line); }}
[data-testid="stSidebar"] .block-container {{ padding-top: 1rem !important; }}
.block-container {{ max-width: 1400px; }}
h1, h2, h3, h4 {{ color: var(--ink); letter-spacing: -0.01em; }}

/* ---------- masthead ---------- */
.mast {{ display:flex; align-items:center; gap:16px; background: linear-gradient(120deg, var(--brand) 0%, var(--brand-dark) 100%);
  color:#fff; border-radius: 20px; padding: 18px 22px; margin-bottom: 14px; box-shadow: 0 10px 30px -12px var(--brand); flex-wrap: wrap; }}
.mast img {{ width:56px; height:56px; border-radius: 14px; background:#fff; object-fit: cover; box-shadow: 0 2px 8px rgba(0,0,0,.15); }}
.mast .logos {{ display:flex; gap:8px; }}
.mast .t1 {{ font-size: 1.45rem; font-weight: 800; line-height:1.15; }}
.mast .t2 {{ opacity:.9; font-size:.92rem; margin-top:2px; }}
.mast .chips {{ margin-left:auto; display:flex; gap:8px; flex-wrap:wrap; }}
.mast .chip {{ background: rgba(255,255,255,.18); border:1px solid rgba(255,255,255,.35); border-radius: 999px; padding: 5px 12px; font-size:.82rem; white-space:nowrap; }}
@media (max-width: 768px) {{ .mast {{ padding:14px; }} .mast .t1 {{ font-size:1.15rem; }} .mast .chips {{ margin-left:0; }} .mast img {{ width:44px; height:44px; }} }}

/* ---------- sidebar cards ---------- */
.sb-head {{ display:flex; align-items:center; gap:10px; margin: 0 0 6px 0; font-weight:700; color: var(--ink); }}
.sb-num {{ display:inline-flex; align-items:center; justify-content:center; width:26px; height:26px; border-radius:999px;
  background: var(--brand); color:#fff; font-size:.85rem; font-weight:800; flex: 0 0 26px; }}
.sb-en {{ color: var(--muted); font-weight:500; font-size:.8rem; }}
div[class*="st-key-sbcard_"] {{ background: #FFFFFF; border: 1px solid var(--line) !important; border-radius: 14px; padding: 12px 12px 8px 12px;
  box-shadow: 0 1px 2px rgba(15,23,42,.04); margin-bottom: 4px; }}
.sb-logo-row {{ display:flex; gap:8px; margin-bottom:8px; }}
.sb-logo-row img {{ width:40px; height:40px; border-radius:10px; object-fit:cover; border:1px solid var(--line); }}

/* pills: segmented control + pills, active state in brand colour */
div[data-testid="stButtonGroup"] button {{
  border-radius: 999px !important; border:1px solid var(--line) !important; background:#fff !important; color: var(--ink) !important;
  margin: 0 4px 4px 0 !important; }}
div[data-testid="stButtonGroup"] button[aria-checked="true"], div[data-testid="stButtonGroup"] button[data-selected="true"] {{
  background: var(--brand) !important; color:#fff !important; border:1px solid var(--brand) !important;
  box-shadow: 0 4px 12px -6px var(--brand); }}
div[data-testid="stButtonGroup"] button[aria-checked="true"] p, div[data-testid="stButtonGroup"] button[data-selected="true"] p {{ color:#fff !important; }}
div[data-testid="stButtonGroup"] button:hover {{ border-color: var(--brand) !important; }}
[data-testid="stSidebar"] div[data-testid="stButtonGroup"] > div {{ gap: 6px; flex-wrap: wrap; }}
div[data-baseweb="slider"] div[role="slider"] {{ background: var(--brand) !important; border-color: var(--brand) !important; }}
label[data-baseweb="radio"] div:first-child {{ border-color: var(--brand) !important; }}

/* top navigation */
div.st-key-nav {{ margin-bottom: 6px; }}
div.st-key-nav div[data-testid="stButtonGroup"] > div {{ gap:6px; flex-wrap: wrap; }}
div.st-key-nav button {{ padding: 6px 14px !important; font-weight:600; }}

/* ---------- KPI & section cards ---------- */
.kpi, .sec {{ background: var(--card); border:1px solid var(--line); border-radius: var(--radius); padding: 14px 16px;
  box-shadow: 0 1px 3px rgba(15,23,42,.05); position: relative; overflow:hidden; transition: transform .12s ease, box-shadow .12s ease; height:100%; }}
.kpi::before, .sec::before {{ content:""; position:absolute; left:0; top:0; bottom:0; width:4px; background: var(--accent, var(--brand)); }}
.kpi .lbl, .sec .lbl {{ font-size:.82rem; color: var(--muted); font-weight:600; display:flex; justify-content:space-between; gap:8px; align-items:center; }}
.kpi .val {{ font-size: 1.45rem; font-weight: 800; color: var(--ink); margin: 6px 0 6px; white-space: nowrap; overflow:hidden; text-overflow: ellipsis; }}
.sec .val {{ font-size: 1.15rem; font-weight: 800; color: var(--ink); margin: 4px 0; white-space: nowrap; }}
.kpi .val.neg, .sec .val.neg {{ color: var(--bad); }}
.foot {{ display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:wrap; }}
.prev {{ font-size:.76rem; color:#94A3B8; }}
.pills {{ display:inline-flex; gap:4px; flex-wrap:wrap; justify-content:flex-end; }}
.pill {{ display:inline-flex; align-items:center; border-radius:999px; padding: 2px 7px; font-size:.72rem; font-weight:500;
  white-space:nowrap; line-height:1.35; border:1px solid transparent; }}
.pill.pct {{ background:#F1F5F9; color:#475569; border:1px solid #E2E8F0; font-weight:600; font-size:.75rem; }}
.pill.good {{ background:#ECFDF5; color:#15803D; border-color:#BBF7D0; }}
.pill.bad {{ background:#FEF2F2; color:#B91C1C; border-color:#FECACA; }}
.pill.flat {{ background:#F8FAFC; color: var(--muted); border-color:#E2E8F0; }}
.pill.okb {{ background:#ECFDF5; color:#15803D; border-color:#BBF7D0; }}
.pill.badb {{ background:#FEF2F2; color:#B91C1C; border-color:#FECACA; }}
.pill.base {{ background: var(--brand); color:#fff; font-weight:600; }}
.pill.goal {{ background:#fff; color: var(--net-ink); border-color: var(--net-line); font-weight:600; }}
.foot .prev {{ flex: 1 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
.foot .pill {{ flex: 0 0 auto; }}

/* hero revenue card */
.kpi.hero {{ background: linear-gradient(135deg, var(--soft) 0%, #FFFFFF 75%); border: 1.5px solid var(--brand); }}
.kpi.hero::before {{ width:5px; }}
.kpi.hero .lbl {{ color: var(--brand-dark); }}
.kpi.hero .val {{ font-size: 1.6rem; color: #0F172A; }}
.cap {{ font-size:.7rem; color:#94A3B8; margin-top:-2px; }}
div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"]:has(.kpi.net) {{ flex-basis: 100% !important; }}
.kpi.net .val {{ font-size: 1.9rem; }}

/* ---------- top control bar ---------- */
div.st-key-topbar {{ background:#FFFFFF; border:1px solid var(--line); border-radius:14px; padding:8px 10px;
  margin: -4px 0 8px; align-items:center !important; gap: 8px !important; box-shadow: 0 1px 2px rgba(15,23,42,.04); }}
div.st-key-topbar div[data-testid="stButtonGroup"] > div {{ gap:4px; flex-wrap: wrap; }}
div.st-key-tb_period button {{ border-radius:999px !important; border:1px solid var(--brand) !important; color: var(--brand-dark) !important;
  background: var(--soft) !important; font-weight:600; }}
div.st-key-tb_period button p {{ color: var(--brand-dark) !important; }}
div.st-key-tb_refresh button {{ border-radius:999px !important; min-width: 40px; }}
div.st-key-period_panel {{ background:#FFFFFF; border:1px solid var(--brand); border-radius:14px; padding: 12px 14px 4px;
  margin-bottom: 10px; box-shadow: 0 10px 26px -18px var(--brand); }}

/* net result spotlight (KPI + ending section card) */
.kpi.net, .sec.net {{ --net-ink:#047857; --net-line:#34D399; border: 2px solid var(--net-line);
  background: linear-gradient(135deg, #ECFDF5 0%, #FFFFFF 80%); box-shadow: 0 10px 26px -16px #059669; }}
.kpi.net.loss, .sec.net.loss {{ --net-ink:#BE123C; --net-line:#FDA4AF;
  background: linear-gradient(135deg, #FFF1F2 0%, #FFFFFF 80%); box-shadow: 0 10px 26px -16px #E11D48; }}
.kpi.net::before, .sec.net::before {{ background: var(--net-ink); width:5px; }}
.kpi.net .lbl, .sec.net .lbl {{ color: var(--net-ink); }}
.kpi.net .val, .sec.net .val {{ font-size:1.6rem; color: var(--net-ink); }}
.goal-tag {{ position:absolute; top:0; right:0; background: var(--net-ink); color:#fff; font-size:.66rem; font-weight:600;
  padding: 3px 10px; border-bottom-left-radius: 10px; letter-spacing:.02em; }}
.kpi.net .lbl, .sec.net .lbl {{ margin-top: 10px; }}
.barrow {{ display:flex; align-items:center; gap:8px; margin: 6px 0 8px; }}
.barrow .bar {{ flex:1 1 auto; margin:0; }}
.kpi .val .pill {{ vertical-align: middle; margin-left: 4px; }}
div[class*="st-key-grid_"] div[class*="st-key-click_"],
div[class*="st-key-grid_"] [data-testid="stElementContainer"],
div[class*="st-key-grid_"] .stMarkdown,
div[class*="st-key-grid_"] [data-testid="stMarkdownContainer"],
div[class*="st-key-grid_"] [data-testid="stMarkdownContainer"] > div,
div[class*="st-key-grid_"] .stMarkdown > div {{ height: 100%; }}
div[class*="st-key-grid_"] [data-testid="stVerticalBlock"] {{ height: 100%; }}
div[class*="st-key-grid_"] .stMarkdown > div, div[class*="st-key-grid_"] [data-testid="stMarkdownContainer"] {{
  margin: 0 !important; padding: 0 !important; }}
.netpct {{ font-size:.8rem; color: var(--net-ink); margin: 2px 0 8px; }}

/* operational cards */
.kpi.ops .val {{ font-size:1.25rem; }}
.formula {{ margin-top:10px; padding-top:8px; border-top:1px dashed #E2E8F0; font-size:.72rem; line-height:1.4; color:#94A3B8; }}

/* responsive wrapping grids */
div[class*="st-key-grid_"] {{ gap: 12px !important; align-items: stretch !important; }}
div[class*="st-key-grid_"] > div[data-testid="stLayoutWrapper"] {{ display:flex; min-width:0; align-self: stretch !important; height:auto !important; }}
div[class*="st-key-grid_"] > div[data-testid="stLayoutWrapper"] > div {{ flex:1 1 auto; }}
div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"] {{ flex: 1 1 calc(25% - 12px); min-width: 240px; }}
div.st-key-grid_ops > div[data-testid="stLayoutWrapper"] {{ flex: 1 1 calc(33.33% - 12px); min-width: 260px; }}
div.st-key-grid_sec > div[data-testid="stLayoutWrapper"] {{ flex: 1 1 calc(20% - 12px); min-width: 190px; }}
@media (max-width: 1100px) {{ div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"],
  div.st-key-grid_ops > div[data-testid="stLayoutWrapper"] {{ flex-basis: calc(50% - 12px); }}
  div.st-key-grid_sec > div[data-testid="stLayoutWrapper"] {{ flex-basis: calc(33.33% - 12px); }} }}
@media (max-width: 560px) {{ div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"],
  div.st-key-grid_ops > div[data-testid="stLayoutWrapper"], div.st-key-grid_sec > div[data-testid="stLayoutWrapper"] {{ flex-basis: 100%; min-width: 0; }} }}
div[class*="st-key-grid_"] .kpi, div[class*="st-key-grid_"] .sec {{ height:100%; }}

/* back button */
div.st-key-back_overview button {{ color: var(--brand-dark) !important; font-weight:600; padding-left:0 !important; }}
div.st-key-back_overview button:hover {{ color: var(--brand) !important; }}
.bar {{ height:6px; background:#F1F5F9; border-radius:999px; overflow:hidden; margin: 6px 0 8px; }}
.bar > span {{ display:block; height:100%; background: var(--accent, var(--brand)); border-radius:999px; }}
.hint {{ margin-top:auto; padding-top:4px; align-self:flex-end; font-size:.7rem; color: var(--muted); font-weight:500; opacity:.35;
  transition: opacity .15s ease, color .15s ease, transform .15s ease; }}
.kpi, .sec {{ display:flex; flex-direction:column; box-sizing: border-box; padding-bottom: 8px; }}
.kpi > *, .sec > * {{ flex-shrink: 0; }}
.kpi.ops {{ padding-bottom: 12px; }}
.kpi.ops .formula {{ margin-top:auto; }}
.kpi.ops .foot {{ margin-bottom: 10px; }}
.bench {{ margin: -2px 0 6px; }}


/* whole-card click target: invisible Streamlit button stretched over the card */
div[class*="st-key-click_"] {{ position: relative; gap: 0 !important; height: 100%; }}
div[class*="st-key-click_"] > div:has(> div[data-testid="stButton"]),
div[class*="st-key-click_"] [data-testid="stElementContainer"]:has(div[data-testid="stButton"]) {{
  position: absolute !important; inset: 0; z-index: 4; margin: 0 !important; width: 100% !important; height: 100% !important; }}
div[class*="st-key-click_"] div[data-testid="stButton"],
div[class*="st-key-click_"] div[data-testid="stButton"] button {{ width: 100% !important; height: 100% !important; min-height: 100%; }}
div[class*="st-key-click_"] div[data-testid="stButton"] button {{ opacity: 0; cursor: pointer; border: none; }}
div[class*="st-key-click_"] .kpi, div[class*="st-key-click_"] .sec {{ cursor: pointer;
  transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease; }}
div[class*="st-key-click_"]:hover .kpi, div[class*="st-key-click_"]:hover .sec {{ transform: translateY(-2px);
  box-shadow: 0 12px 26px -14px rgba(15,23,42,.35); border-color: var(--accent, var(--brand)); }}
div[class*="st-key-click_"]:hover .kpi.net, div[class*="st-key-click_"]:hover .sec.net {{ border-color: var(--net-ink); }}
div[class*="st-key-click_"]:hover .hint {{ opacity: 1; color: var(--brand-dark); transform: translateX(2px); }}
div[class*="st-key-click_"]:active .kpi, div[class*="st-key-click_"]:active .sec {{ transform: translateY(0); }}

/* ---------- alerts ---------- */
.alerts {{ max-height: 560px; overflow-y: auto; background: var(--card); border:1px solid var(--line); border-radius: var(--radius); padding: 14px 16px; }}
.alert {{ display:flex; gap:10px; padding: 8px 10px; border-radius: 10px; margin: 6px 0; font-size:.9rem; line-height:1.45; }}
.alert .ic {{ flex: 0 0 auto; }}
.alert.bad {{ background:#FEF3F2; border-left: 3px solid var(--bad); }}
.alert.warn {{ background:#FFFAEB; border-left: 3px solid #F79009; }}
.alert.good {{ background:#ECFDF3; border-left: 3px solid var(--good); }}
.alert.info {{ background:#F1F5F9; border-left: 3px solid var(--muted); }}

/* ---------- section headings ---------- */
.h {{ display:flex; align-items:baseline; gap:4px 10px; margin: 18px 0 8px; flex-wrap: wrap; }}
.h .t {{ font-size: 1.1rem; font-weight: 800; color: var(--ink); }}
.h .s {{ font-size: .82rem; color: var(--muted); }}

/* ---------- tables ---------- */
.tbl-wrap {{ width:100%; overflow-x:auto; -webkit-overflow-scrolling: touch; border:1px solid var(--line); border-radius: 14px; background:#fff; }}
table.pl {{ border-collapse: separate; border-spacing:0; width:100%; font-size:.84rem; }}
table.pl th, table.pl td {{ padding: 7px 10px; border-bottom: 1px solid #F1F5F9; white-space: nowrap; text-align:right; }}
table.pl th {{ position: sticky; top:0; background: var(--soft); color: var(--brand-dark); font-weight:700; z-index:2; }}
table.pl td:first-child, table.pl th:first-child {{ text-align:left; position: sticky; left:0; background:#fff; z-index:1; max-width: 340px; overflow:hidden; text-overflow: ellipsis; }}
table.pl th:first-child {{ background: var(--soft); z-index:3; }}
table.pl tr.header td {{ background: #F8FAFC; font-weight:800; color: var(--muted); letter-spacing:.04em; font-size:.75rem; }}
table.pl tr.section td {{ font-weight:700; background:#FCFCFD; }}
table.pl tr.section td:first-child {{ background:#FCFCFD; }}
table.pl tr.item td:first-child {{ padding-left: 26px; color:#334155; }}
table.pl tr.total td {{ font-weight:800; background: var(--soft); }}
table.pl tr.total td:first-child {{ background: var(--soft); }}
table.pl tr.ratio td {{ font-style: italic; color: var(--muted); }}
table.pl td.neg {{ color: var(--bad); }}
table.pl td.pc {{ color: var(--muted); font-size:.78rem; }}
.mini-bar {{ display:inline-block; height:8px; border-radius:999px; background: var(--brand); vertical-align: middle; margin-right:6px; }}

/* drill header */
.drill-head {{ background: linear-gradient(120deg, var(--soft), #fff); border:1px solid var(--line); border-radius: 18px; padding: 16px 18px; margin: 6px 0 12px; }}
.drill-head .t {{ font-size:1.25rem; font-weight:800; color:var(--ink); }}
.drill-head .grid {{ display:flex; gap:22px; flex-wrap:wrap; margin-top:8px; }}
.drill-head .k {{ font-size:.78rem; color: var(--muted); }}
.drill-head .v {{ font-size:1.15rem; font-weight:800; color: var(--ink); }}

.stDownloadButton button {{ background: var(--brand) !important; color:#fff !important; border:none !important; border-radius: 10px !important; }}
.stDownloadButton button p {{ color:#fff !important; }}
div[data-testid="stElementContainer"]:has(iframe[height="0"]) {{ display:none; }}
/* ---------- donut, simulator, spotlight ---------- */
div.st-key-donutcard, div.st-key-simcard {{ background:#FFFFFF; border:1px solid var(--line); border-radius: var(--radius);
  padding: 12px 14px; box-shadow: 0 1px 3px rgba(15,23,42,.05); height:100%; }}
.donut-title, .sim-title {{ font-weight:800; color: var(--ink); font-size:1rem; }}
.sim-title span {{ font-weight:500; color: var(--muted); font-size:.85rem; }}
.legend-strip {{ display:flex; flex-wrap:wrap; gap:6px 12px; font-size:.75rem; color:#334155; margin-top:-6px; }}
.legend-strip .lg {{ display:inline-flex; align-items:center; gap:5px; }}
.legend-strip i {{ width:10px; height:10px; border-radius:3px; display:inline-block; }}
.sim-result {{ display:grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap:8px; background: var(--soft);
  border-radius: 12px; padding: 10px 12px; margin-top: 4px; }}
.sim-result .k {{ font-size:.7rem; color: var(--muted); line-height:1.25; }}
.sim-result .v {{ font-size:1.05rem; font-weight:800; color: var(--ink); margin-top:2px; white-space:nowrap; }}
.sim-result .v.neg {{ color: var(--bad); }}
.sim-result .v.diff.good {{ color:#15803D; }}
.sim-result .v.diff.bad {{ color:#B91C1C; }}
.sim-note {{ font-size:.7rem; color:#94A3B8; margin-top:6px; }}
@media (max-width: 560px) {{ .sim-result {{ grid-template-columns: 1fr 1fr; }} .sim-result > div:last-child {{ grid-column: 1 / -1; }} }}
div.st-key-spotlight button {{ border-radius:999px !important; background: #FFF7ED !important; border:1px solid #FDBA74 !important;
  color:#9A3412 !important; padding: 4px 14px !important; min-height: 0 !important; box-shadow: 0 4px 14px -10px #EA580C;
  transition: transform .22s cubic-bezier(0.34,1.56,0.64,1), box-shadow .22s ease; text-align:left; }}
div.st-key-spotlight button p {{ color:#9A3412 !important; font-size:.85rem; font-weight:600; white-space: normal; }}
div.st-key-spotlight button:hover {{ transform: translateY(-2px); box-shadow: 0 10px 20px -12px #EA580C; }}


/* ---------- mobile-native drill-down ---------- */
.drv-card {{ background:#FFFFFF; border:1px solid var(--line); border-radius: var(--radius); padding: 14px 16px; overflow:hidden; }}
.drv-title {{ font-weight:800; color: var(--ink); margin-bottom: 8px; font-size: .98rem; }}
.drv {{ padding: 8px 0; border-bottom: 1px solid #F1F5F9; }}
.drv:last-child {{ border-bottom: none; }}
.drv-top {{ display:flex; justify-content:space-between; align-items:baseline; gap:10px; }}
.drv-name {{ text-align:left; font-size:.84rem; color:#1E293B; line-height:1.35; min-width:0; overflow-wrap:anywhere; }}
.code {{ display:inline-block; font-size:.7rem; font-weight:700; color:#475569; background:#F1F5F9; border:1px solid #E2E8F0;
  border-radius:6px; padding: 0 5px; margin-right:6px; vertical-align: 1px; }}
.drv-val {{ white-space:nowrap; font-size:.8rem; font-weight:700; color: var(--ink); flex:0 0 auto; }}
.drv-val.neg {{ color: var(--bad); }}
.drv-bar {{ height:8px; border-radius:999px; background:#F1F5F9; margin-top:6px; overflow:hidden; }}
.drv-bar > span {{ display:block; height:100%; border-radius:999px; }}

.subc-list {{ display:flex; flex-direction:column; gap:8px; width:100%; overflow-x:hidden; }}
.subc {{ width:100%; box-sizing:border-box; background:#FFFFFF; border:1px solid var(--line); border-left:4px solid var(--accent);
  border-radius: 12px; padding: 10px 12px; overflow:hidden; }}
div[class*="st-key-click_comp_"] .subc {{ margin-bottom: 0; cursor:pointer;
  transition: transform .22s cubic-bezier(0.34,1.56,0.64,1), box-shadow .22s ease; }}
div[class*="st-key-click_comp_"]:hover .subc {{ transform: translateY(-2px); box-shadow: 0 10px 24px rgba(15,23,42,.08); }}
.subc-top {{ display:flex; justify-content:space-between; align-items:flex-start; gap:10px; flex-wrap:wrap; }}
.subc-name {{ text-align:left; font-size:.86rem; font-weight:600; color:#1E293B; line-height:1.35; flex: 1 1 220px; min-width:0; overflow-wrap:anywhere; }}
.subc-pills {{ display:flex; gap:4px; flex-wrap:wrap; justify-content:flex-end; flex: 0 1 auto; }}
.subc-bot {{ display:flex; justify-content:space-between; align-items:center; gap:8px 12px; flex-wrap:wrap; margin-top:6px; }}
.subc-amt {{ font-size:1.02rem; font-weight:800; color: var(--ink); display:flex; flex-direction:column; }}
.subc-amt.neg {{ color: var(--bad); }}
.subc-amt .avg {{ font-size:.7rem; font-weight:500; color:#94A3B8; margin-top:1px; }}
.subc-cmp {{ display:flex; align-items:center; gap:6px; flex-wrap:wrap; justify-content:flex-end; margin-left:auto; }}
@media (max-width: 560px) {{
  .subc-pills {{ justify-content:flex-start; }}
  .drill-head .grid {{ gap: 10px 18px; }}
  .drill-head .v {{ font-size: 1rem; }}
  div.st-key-nav button {{ padding: 4px 10px !important; font-size: .82rem; }}
}}

/* ---------- compact phone chrome so drill-down content starts high on the screen ---------- */
@media (max-width: 560px) {{
  .block-container {{ padding-top: .5rem !important; }}
  .mast {{ padding: 10px 12px; gap: 10px; border-radius: 14px; margin-bottom: 8px; flex-wrap: nowrap; }}
  .mast img {{ width: 36px; height: 36px; border-radius: 10px; }}
  .mast .t1 {{ font-size: 1.02rem; }}
  .mast .t2, .mast .chips {{ display: none; }}
  div.st-key-topbar {{ padding: 6px 8px; gap: 6px !important; margin-bottom: 6px; }}
  div.st-key-topbar button {{ padding: 3px 10px !important; min-height: 30px !important; font-size: .8rem; }}
  div.st-key-topbar button p {{ font-size: .8rem; }}
  div.st-key-nav div[data-testid="stButtonGroup"] > div {{ display: grid !important; grid-template-columns: 1fr 1fr; gap: 6px; }}
  div.st-key-nav button {{ width: 100%; justify-content: flex-start; padding: 5px 8px !important; min-height: 32px !important; }}
  div.st-key-nav button p {{ font-size: .76rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  div.st-key-back_overview button {{ min-height: 28px !important; padding-top: 0 !important; padding-bottom: 0 !important; }}
}}
/* ---------- tactile spring micro-interactions ---------- */
div[class*="st-key-click_"] .kpi, div[class*="st-key-click_"] .sec {{
  transition: transform 0.22s cubic-bezier(0.34, 1.56, 0.64, 1), box-shadow 0.22s ease, border-color 0.22s ease !important; }}
div[class*="st-key-click_"]:hover .kpi, div[class*="st-key-click_"]:hover .sec {{
  transform: translateY(-3px) scale(1.012); box-shadow: 0 10px 24px rgba(15, 23, 42, 0.08); }}
div[class*="st-key-click_"]:active .kpi, div[class*="st-key-click_"]:active .sec {{ transform: scale(0.985); }}

/* ---------- compact 2-column phone grid ---------- */
@media (max-width: 560px) {{
  div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"],
  div.st-key-grid_sec > div[data-testid="stLayoutWrapper"] {{ flex: 1 1 calc(50% - 8px) !important; min-width: 0 !important; }}
  div.st-key-grid_kpi, div.st-key-grid_sec {{ gap: 8px !important; }}
  div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"]:has(.kpi.net),
  div.st-key-grid_sec > div[data-testid="stLayoutWrapper"]:has(.sec.net) {{ flex-basis: 100% !important; }}
  div[class*="st-key-grid_"] .kpi, div[class*="st-key-grid_"] .sec {{ padding: 10px 10px 6px; border-radius: 12px; }}
  div[class*="st-key-grid_"] .kpi .val, div[class*="st-key-grid_"] .sec .val {{ font-size: .98rem !important; white-space: normal; word-break: break-word; }}
  div[class*="st-key-grid_"] .kpi.net .val, div[class*="st-key-grid_"] .sec.net .val {{ font-size: 1.35rem !important; }}
  div[class*="st-key-grid_"] .lbl {{ font-size: .72rem; flex-direction: column; align-items: flex-start; gap: 3px; }}
  div[class*="st-key-grid_"] .pills {{ justify-content: flex-start; }}
  div[class*="st-key-grid_"] .foot {{ flex-direction: column; align-items: flex-start; gap: 3px; }}
  div[class*="st-key-grid_"] .prev, div[class*="st-key-grid_"] .cap {{ font-size: .66rem; white-space: normal; }}
  div[class*="st-key-grid_"] .hint {{ display:none; }}
  .goal-tag {{ font-size:.6rem; padding: 2px 8px; }}
}}

{CASHFLOW_CSS}
"""
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


CASHFLOW_CSS = """
/* ---------- KPI row: 5 cards + full-width net strip ---------- */
div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"] { flex: 1 1 calc(20% - 12px) !important; min-width: 190px !important; }
div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"]:has(.kpi.strip) { flex-basis: 100% !important; }
.kpi .foot .prev { white-space: nowrap; }
.kpi.close .lbl .pill { font-weight:700; }
.kpi.strip .val { font-size: 1.6rem; }
@media (max-width: 1100px) {
  div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"] { flex-basis: calc(33.33% - 12px) !important; } }
@media (max-width: 768px) {
  div.st-key-grid_kpi { gap: 8px !important; }
  div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"] { flex: 1 1 calc(50% - 8px) !important; min-width: 0 !important; }
  div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"]:has(.kpi.close),
  div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"]:has(.kpi.strip) { flex-basis: 100% !important; }
  div.st-key-grid_kpi .kpi { padding: 10px 10px 8px; border-radius: 12px; }
  div.st-key-grid_kpi .kpi .val { font-size: 1.05rem !important; white-space: nowrap; overflow: visible; margin: 4px 0; }
  div.st-key-grid_kpi .kpi.close .val, div.st-key-grid_kpi .kpi.strip .val { font-size: 1.35rem !important; }
  div.st-key-grid_kpi .lbl { font-size: .72rem; flex-direction: column; align-items: flex-start; gap: 3px; }
  div.st-key-grid_kpi .lbl .pill { font-size: .62rem; padding: 1px 6px; }
  div.st-key-grid_kpi .foot { flex-direction: column; align-items: flex-start; gap: 1px; }
  div.st-key-grid_kpi .prev { font-size: .68rem; white-space: nowrap; }
  div.st-key-grid_kpi .kpi.close .foot, div.st-key-grid_kpi .kpi.strip .foot { flex-direction: row; gap: 12px; }
}

/* ---------- cash-flow statement ---------- */
div.st-key-cftable { gap: 6px !important; }
div.st-key-cftable [data-testid="stElementContainer"] { margin: 0 !important; }
div.st-key-cftable [data-testid="stMarkdownContainer"], div.st-key-cftable .stMarkdown { margin: 0 !important; }
div.st-key-cftable [data-testid="stMarkdownContainer"] > div { margin-bottom: 0 !important; }
div[class*="st-key-more_"] { margin-top: 6px !important; }
.cf-grid { display:grid; grid-template-columns: minmax(0, 1fr) auto; gap: 4px 14px; align-items:center; }
.cf-colhead { padding: 8px 16px; font-size:.72rem; font-weight:700; color: var(--brand-dark); text-transform: uppercase;
  letter-spacing:.04em; background: var(--soft); border-radius: 12px; }
.cf-fig { text-align:right; font-variant-numeric: tabular-nums; min-width: 0; }
.cf-tot { font-weight:800; font-size: .98rem; color: var(--ink); white-space: nowrap; }
.cf-tot.neg { color: var(--bad); } .cf-tot.pos { color:#15803D; } .cf-tot.zero { color:#CBD5E1; }
.cf-split { display:flex; justify-content:flex-end; gap: 4px 12px; flex-wrap: wrap; margin-top: 2px; }
.cf-split span { font-size: .72rem; color: #64748B; white-space: nowrap; font-weight: 600; }
.cf-split span.neg { color: #B4534B; } .cf-split span.zero { color:#CBD5E1; font-weight:500; }
.cf-block { margin: 14px 0 2px; padding: 0 4px; display:flex; align-items:baseline; gap:10px; flex-wrap:wrap; }
.cf-block .t { font-weight:800; font-size:.86rem; letter-spacing:.06em; color: var(--ink); }
.cf-block .s { font-size:.76rem; color: var(--muted); }
.cf-row { background:#FFFFFF; border:1px solid var(--line); border-radius: 12px; padding: 10px 16px; position:relative;
  box-shadow: 0 1px 2px rgba(15,23,42,.04); }
.cf-row::before { content:""; position:absolute; left:0; top:8px; bottom:8px; width:3px; border-radius: 3px; background: var(--accent, var(--brand)); opacity:.55; }
.cf-name { display:flex; align-items:flex-start; gap:8px; min-width:0; font-weight:700; color: var(--ink); font-size:.9rem; line-height:1.3; }
.cf-name .chev { display:inline-flex; width:20px; height:20px; border-radius:6px; align-items:center; justify-content:center;
  background: var(--soft); color: var(--brand-dark); font-size:.7rem; flex: 0 0 20px; transition: transform .18s ease; margin-top:1px; }
.cf-row.open .cf-name .chev { transform: rotate(90deg); background: var(--brand); color:#fff; }
.cf-name .nm { min-width:0; overflow-wrap:anywhere; }          /* wraps onto 2 lines, never «…» */
.cf-name .al { display:block; color: var(--muted); font-weight:500; font-size:.74rem; margin-top:1px; }
.cf-name .cnt { display:inline-block; margin-left:6px; font-size:.66rem; font-weight:600; color:#475569; background:#F1F5F9;
  border:1px solid #E2E8F0; border-radius:999px; padding: 0 7px; vertical-align: 2px; }
.cf-name .code { margin: 1px 0 0 0; flex: 0 0 auto; }
.cf-row.open { border-color: var(--brand); box-shadow: 0 8px 20px -14px var(--brand); border-bottom-left-radius: 4px; border-bottom-right-radius: 4px; }
div[class*="st-key-click_grp_"] { position:relative; gap:0 !important; }
div[class*="st-key-click_grp_"] .cf-row { cursor:pointer; transition: transform .2s cubic-bezier(0.34,1.56,0.64,1), box-shadow .2s ease, border-color .2s ease; }
div[class*="st-key-click_grp_"]:hover .cf-row { transform: translateY(-1px); border-color: var(--brand); box-shadow: 0 10px 22px -16px rgba(15,23,42,.45); }
div[class*="st-key-click_grp_"]:active .cf-row { transform: scale(.995); }
.cf-sub { padding: 10px 16px; border-radius: 12px; background: #F8FAFC; border: 1px dashed #E2E8F0; }
.cf-sub .cf-name { font-weight:800; }
.cf-total { padding: 12px 16px; border-radius: 14px; background: linear-gradient(120deg, var(--soft), #FFFFFF); border:1.5px solid var(--brand); }
.cf-total .cf-name, .cf-total .cf-tot { font-weight:800; font-size:1rem; }
.cf-bal { padding: 10px 16px; border-radius: 12px; background:#FFFFFF; border:1px solid var(--line); }
.cf-bal .cf-name { color:#334155; }
.pct-s { display:inline-block; margin-right:8px; padding: 1px 8px; border-radius:999px; font-size:.68rem; font-weight:700;
  color:#334155; background:#F1F5F9; border:1px solid #E2E8F0; vertical-align: 2px; font-variant-numeric: tabular-nums; }
.cf-block.blk-int { margin-top: 26px; padding: 10px 12px; border-radius: 12px; background: #F0F9FF;
  border: 1px dashed #7DD3FC; }
.cf-block.blk-int .t { color:#0369A1; }
.cf-block.blk-in .t { color:#15803D; }
.cf-check { display:inline-flex; align-items:center; gap:4px; font-size:.74rem; font-weight:700; border-radius:999px; padding: 2px 10px; }
.cf-check.ok { background:#ECFDF5; color:#15803D; border:1px solid #BBF7D0; }
.cf-check.bad { background:#FEF2F2; color:#B91C1C; border:1px solid #FECACA; }
.cf-split .cf-check { font-size:.66rem; padding: 1px 8px; }

/* expanded group: two-line transaction cards */
div[class*="st-key-cfdet_"] { margin: -7px 0 0 14px !important; width: auto !important; max-width: calc(100% - 14px);
  background:#FFFFFF; border:1px solid var(--brand); border-top:none; border-left: 3px solid var(--brand);
  border-radius: 0 0 12px 12px; padding: 4px 12px 10px; gap: 6px !important; }
.cf-tx { padding: 8px 2px; border-bottom: 1px solid #F1F5F9; }
.cf-tx:last-child { border-bottom: none; }
.cf-tx .l1 { display:flex; justify-content:space-between; align-items:baseline; gap: 10px; }
.cf-tx .who { font-weight:600; color:#1E293B; font-size:.86rem; min-width:0; overflow-wrap:anywhere; line-height:1.3; }
.cf-tx .amt { font-weight:800; font-size:.88rem; white-space:nowrap; font-variant-numeric: tabular-nums; }
.cf-tx .amt.neg { color: var(--bad); } .cf-tx .amt.pos { color:#15803D; }
.cf-tx .l2 { display:flex; align-items:center; gap: 4px 8px; flex-wrap: wrap; margin-top: 3px; font-size:.75rem; }
.cf-tx .when { color: var(--muted); white-space:nowrap; font-variant-numeric: tabular-nums; }
.cf-tx .why { color:#64748B; min-width:0; overflow-wrap:anywhere; }
.cf-tx .why::before { content:"· "; color:#CBD5E1; }
.src { display:inline-flex; align-items:center; gap:4px; border-radius:999px; padding: 1px 8px; font-size:.68rem; font-weight:600; white-space:nowrap; }
.src.bank { background:#EFF6FF; color:#1D4ED8; border:1px solid #BFDBFE; }
.src.cash { background:#F0FDF4; color:#15803D; border:1px solid #BBF7D0; }
.tag-refund { display:inline-block; margin-left:6px; font-size:.66rem; font-weight:700; color:#15803D; background:#ECFDF5;
  border:1px solid #BBF7D0; border-radius:999px; padding: 0 6px; }
div[class*="st-key-more_"] button { border-radius:999px !important; border:1px solid var(--brand) !important; background: var(--soft) !important;
  color: var(--brand-dark) !important; font-weight:600; padding: 2px 14px !important; min-height: 30px !important; }
div[class*="st-key-more_"] button p { color: var(--brand-dark) !important; font-size:.8rem; }
div.st-key-cf_tools { gap: 8px !important; }
div.st-key-cf_tools button { border-radius:999px !important; padding: 2px 14px !important; min-height: 32px !important; }

/* review & rulebook */
div[class*="st-key-q_"] { background:#FFFFFF; border:1px solid var(--line); border-radius: 14px; padding: 12px 14px;
  box-shadow: 0 1px 2px rgba(15,23,42,.04); }
div[class*="st-key-q_"]:has(.dir.in) { border-left: 4px solid #16A34A; }
div[class*="st-key-q_"]:has(.dir.out) { border-left: 4px solid var(--bad); }
.q-head { display:flex; justify-content:space-between; gap:10px; flex-wrap:wrap; align-items:flex-start; }
.q-who { font-weight:700; color: var(--ink); font-size:.92rem; overflow-wrap:anywhere; }
.q-why { color:#475569; font-size:.82rem; margin-top:2px; overflow-wrap:anywhere; }
.q-amt { font-weight:800; white-space:nowrap; text-align:right; }
.q-amt.neg { color: var(--bad); } .q-amt.pos { color:#15803D; }
.q-meta { font-size:.72rem; color: var(--muted); margin-top:4px; }
.dir { display:inline-block; font-size:.64rem; font-weight:800; letter-spacing:.04em; border-radius:999px; padding: 1px 8px; margin-bottom:4px; }
.dir.in { background:#ECFDF5; color:#15803D; border:1px solid #BBF7D0; }
.dir.out { background:#FEF2F2; color:#B91C1C; border:1px solid #FECACA; }
.approved { display:inline-flex; gap:6px; align-items:center; background:#ECFDF5; color:#047857; border:1px solid #34D399;
  border-radius:999px; padding: 3px 12px; font-weight:700; font-size:.8rem; }

@media (max-width: 768px) {
  .cf-colhead { display:none; }
  .cf-row, .cf-sub, .cf-total, .cf-bal { padding: 9px 10px 9px 12px; }
  .cf-grid { gap: 4px 8px; }
  .cf-name { font-size:.84rem; gap:6px; }
  .cf-name .code { display:none; }
  .cf-name .al { font-size:.68rem; }
  .cf-tot { font-size:.88rem; }
  .pct-s { display:table; margin: 0 0 2px auto; font-size:.62rem; }
  .cf-split { flex-direction: column; align-items:flex-end; gap: 0; }
  .cf-split span { font-size:.66rem; }
  div[class*="st-key-cfdet_"] { margin-left: 6px !important; max-width: calc(100% - 6px); padding: 2px 8px 8px; }
  .cf-tx .who { font-size:.82rem; } .cf-tx .amt { font-size:.84rem; }
}
"""


# ---------------------------------------------------------------------------
# Assets & layout pieces
# ---------------------------------------------------------------------------
@lru_cache(maxsize=8)
def logo_data_uri(name: str | None) -> str | None:
    if not name:
        return None
    path = C.ASSETS_DIR / name
    if not path.exists():
        return None
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def brand_logos(brand: str) -> list[str]:
    keys = [C.BRAND_CHINA, C.BRAND_NANI] if brand == C.BRAND_ALL else [brand]
    return [u for u in (logo_data_uri(C.BRANDS[k]["logo"]) for k in keys) if u]


@contextmanager
def sidebar_card(n: int, title: str, title_en: str = ""):
    with st.sidebar.container(key=f"sbcard_{n}"):
        en = f' <span class="sb-en">({esc(title_en)})</span>' if title_en else ""
        st.markdown(f'<div class="sb-head"><span class="sb-num">{n}</span>{esc(title)}{en}</div>',
                    unsafe_allow_html=True)
        yield


def masthead(brand: str, subtitle: str, chips: list[str]) -> None:
    b = C.BRANDS[brand]
    logos = "".join(f'<img src="{u}" alt="logo"/>' for u in brand_logos(brand))
    st.markdown(
        f'<div class="mast"><div class="logos">{logos}</div>'
        f'<div><div class="t1">{esc(b["label"])} · Դրամական հոսքեր</div>'
        f'<div class="t2">{esc(b["label_en"])} · {esc(subtitle)}</div></div>'
        f'<div class="chips">{"".join(f"<span class=chip>{esc(c)}</span>" for c in chips if c)}</div></div>',
        unsafe_allow_html=True)


def heading(title: str, sub: str = "") -> None:
    st.markdown(f'<div class="h"><span class="t">{esc(title)}</span><span class="s">{esc(sub)}</span></div>',
                unsafe_allow_html=True)


def clickable(key: str, card_html: str, on_click, args=()) -> None:
    """Card HTML with an invisible full-size Streamlit button on top (P&L pattern)."""
    with st.container(key=f"click_{key}"):
        st.markdown(card_html, unsafe_allow_html=True)
        st.button("Բացել", key=f"btn_{key}", on_click=on_click, args=args, width="stretch")


@contextmanager
def card_grid(key: str):
    with st.container(horizontal=True, key=f"grid_{key}", gap="small"):
        yield


def kpi_card(label: str, value: float, accent: str = "var(--brand)", variant: str = "", foot: str = "",
             pill: str = "", hint: str = "", pill_html: str = "") -> str:
    neg = " neg" if value is not None and value < -0.5 else ""
    pill_html = pill_html or (f'<span class="pill pct">{esc(pill)}</span>' if pill else "")
    hint_html = f'<div class="hint">{esc(hint)}</div>' if hint else ""
    return (f'<div class="kpi {variant}" style="--accent:{accent}"><div class="lbl"><span>{esc(label)}</span>{pill_html}</div>'
            f'<div class="val{neg}">{fmt_amd(value)}</div><div class="foot">{foot}</div>{hint_html}</div>')


def go_nav(nav: str) -> None:
    st.session_state["nav"] = nav
    st.session_state["_scroll_top"] = time.time()


def scroll_to_top() -> None:
    token = st.session_state.pop("_scroll_top", None)
    if not token:
        return
    components.html(
        f"""<script>/* {token} */
        (function() {{
          const w = window.parent, d = w.document;
          function reset() {{
            try {{ w.scrollTo({{top: 0, left: 0, behavior: 'instant'}}); }} catch (e) {{ w.scrollTo(0, 0); }}
            [d.documentElement, d.body, d.querySelector('section.main'), d.querySelector('[data-testid="stMain"]'),
             d.querySelector('[data-testid="stAppViewContainer"]'), d.querySelector('.main')]
              .forEach(n => {{ if (n) {{ n.scrollTop = 0; }} }});
          }}
          [0, 60, 150, 300, 600].forEach(t => setTimeout(reset, t));
        }})();</script>""",
        height=0,
    )
