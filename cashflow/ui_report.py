"""Page 1 — Դրամական հոսքերի հաշվետվություն (clickable group accordions, >15 rows smart collapse)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from . import config as C
from .report import Report, periods_label
from .theme import card_grid, clickable, esc, fmt_amd, go_nav, heading, kpi_card

OPEN_KEY, MORE_KEY = "cf_open", "cf_more"
BLOCK_ACCENT = {"in": "#16A34A", "op": "var(--brand)", "fin": "#6366F1", "int": "#0EA5E9", "unc": "#F59E0B"}  # noqa: E501
BLOCK_TOTAL_LABEL = C.BLOCK_TOTAL_LABEL


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------
def _state(key: str) -> set:
    if key not in st.session_state:
        st.session_state[key] = set()
    return st.session_state[key]


def toggle(key: str, g: str) -> None:
    s = _state(key)
    s.symmetric_difference_update({g})


def set_open(groups: list[str]) -> None:
    st.session_state[OPEN_KEY] = set(groups)


# ---------------------------------------------------------------------------
# HTML pieces
# ---------------------------------------------------------------------------
def _cls(v: float, pos: bool = True) -> str:
    return "zero" if abs(v) < 0.5 else ("neg" if v < 0 else ("pos" if pos else ""))


def _amts(d, pct: str = "") -> str:
    """Total in bold (+ optional «% of actual sales» pill), with 🏦 Bank and 💵 Cash right under it."""
    pill = f'<span class="pct-s" title="% իրական վաճառքից">{esc(pct)}</span>' if pct else ""
    return (f'<div class="cf-fig"><div class="cf-tot {_cls(d["total"])}">{pill}{fmt_amd(d["total"], dash_zero=True)}</div>'
            f'<div class="cf-split"><span class="{_cls(d["bank"], False)}">🏦 {fmt_amd(d["bank"], dash_zero=True)}</span>'
            f'<span class="{_cls(d["cash"], False)}">💵 {fmt_amd(d["cash"], dash_zero=True)}</span></div></div>')


def _line(cls: str, name_html: str, d: dict, extra_style: str = "", pct: str = "") -> str:
    return f'<div class="{cls} cf-grid" style="{extra_style}"><div class="cf-name">{name_html}</div>{_amts(d, pct)}</div>'


def _src_pill(rec, multi_bank: bool) -> str:
    if rec.source == "cash":
        return '<span class="src cash">💵 Դրամարկղ</span>'
    tag = f" · {esc(rec.account_tag)}" if multi_bank else ""
    return f'<span class="src bank">🏦 Բանկ{tag}</span>'


def _detail_html(rows: pd.DataFrame, group: str, multi_bank: bool, tag_groups: bool = False) -> str:
    """Each transaction as a compact two-line card (no horizontal scrolling on phones).
    Line 1: payee / item + bold amount.  Line 2: 🏦/💵 badge · date · purpose."""
    parts = []
    for rec in rows.itertuples(index=False):
        who = rec.vendor or rec.purpose or "—"
        why = rec.purpose if rec.vendor else (rec.cls or "")
        when = rec.date.strftime("%d.%m.%Y") if pd.notna(rec.date) else "—"
        cls = "neg" if rec.amount < 0 else "pos"
        refund = (f'<span class="tag-refund">{esc(C.GROUPS[rec.group]["label"])}</span>' if tag_groups
                  else ('<span class="tag-refund">Հարկերի վերադարձ</span>' if group == "taxes" and rec.amount > 0 else ""))
        title = esc(f"{rec.sheet} · տող {rec.row} · {rec.reason or 'առանց կանոնի'}")
        why_html = f'<span class="why">{esc(why)}</span>' if why else ""
        parts.append(
            f'<div class="cf-tx" title="{title}"><div class="l1"><span class="who">{esc(who)}{refund}</span>'
            f'<span class="amt {cls}">{fmt_amd(rec.amount)}</span></div>'
            f'<div class="l2">{_src_pill(rec, multi_bank)}<span class="when">{when}</span>{why_html}</div></div>')
    return "".join(parts)


# ---------------------------------------------------------------------------
# KPIs
# ---------------------------------------------------------------------------
def _card(html: str) -> None:
    """One container per card so the wrapping grid can size each card (P&L pattern)."""
    with st.container():
        st.markdown(html, unsafe_allow_html=True)


def _group_cols(rep: Report, key: str) -> dict:
    if key in rep.groups.index:
        r = rep.groups.loc[key]
        return {"bank": float(r["bank"]), "cash": float(r["cash"]), "total": float(r["total"])}
    return {"bank": 0.0, "cash": 0.0, "total": 0.0}


def _split_foot(d: dict) -> str:
    return (f'<span class="prev">🏦 Բանկ {fmt_amd(d["bank"])}</span>'
            f'<span class="prev">💵 Դրամարկղ {fmt_amd(d["cash"])}</span>')


def kpis(rep: Report) -> None:
    """5 cards (Opening · Sales · Operating expenses · CapEx · Closing) + full-width net cash flow strip."""
    sales = _group_cols(rep, "sales")
    capex = _group_cols(rep, "capex")
    expenses = rep.blocks.get("op", {"bank": 0.0, "cash": 0.0, "total": 0.0})
    diff = rep.diff["total"]
    badge = ('<span class="pill good">✓ Δ 0 ֏</span>' if rep.reconciled
             else f'<span class="pill bad">Δ {fmt_amd(diff)}</span>')
    net = {k: rep.closing_calc[k] - rep.opening[k] for k in ("bank", "cash", "total")}
    with card_grid("kpi"):
        _card(kpi_card("Սկզբնական մնացորդ", rep.opening["total"], variant="hero", foot=_split_foot(rep.opening)))
        _card(kpi_card("Վաճառքից մուտքեր", sales["total"], "#16A34A", foot=_split_foot(sales), pill="100%"))
        _card(kpi_card("Ընդամենը ծախսեր", expenses["total"], "#F59E0B", foot=_split_foot(expenses),
                       pill=f"{pct_of_sales(expenses['total'], sales['total'])} վաճառքից"))
        _card(kpi_card("CapEx (Կապիտալ ծախսեր)", capex["total"], "#6366F1", foot=_split_foot(capex)))
        _card(kpi_card("Վերջնական մնացորդ", rep.closing_stated["total"], "#0EA5E9", variant="close",
                       foot=_split_foot(rep.closing_stated), pill_html=badge))
        loss = " loss" if net["total"] < 0 else ""
        _card(
            f'<div class="kpi net strip{loss}"><span class="goal-tag">Զուտ դրամական հոսք</span>'
            f'<div class="lbl"><span>Մնացորդի փոփոխություն · {esc(periods_label(rep.periods))}</span></div>'
            f'<div class="val">{fmt_amd(net["total"], sign=True)}</div>'
            f'<div class="foot">{_split_foot(net)}</div></div>')
    if rep.n_unclassified:
        with st.container(key="spotlight"):
            st.button(f"❓ {rep.n_unclassified} չդասակարգված գործարք (մուտք և ելք) · անցնել ստուգման →",
                      key="go_review", on_click=go_nav, args=("review",))


# ---------------------------------------------------------------------------
# Statement with accordions
# ---------------------------------------------------------------------------
def _sum(rep: Report, groups: list[str]) -> dict:
    t = rep.txns[rep.txns["group"].isin(groups)] if not rep.txns.empty else rep.txns
    bank = float(t.loc[t["source"] == "bank", "amount"].sum()) if len(t) else 0.0
    cash = float(t.loc[t["source"] == "cash", "amount"].sum()) if len(t) else 0.0
    return {"bank": bank, "cash": cash, "total": bank + cash, "n": len(t)}


def pct_of_sales(value: float, sales: float) -> str:
    """Outflow ÷ actual sales inflows (internal transfers and borrowings are never in either)."""
    if sales <= 0.5:
        return "—"
    return f"{abs(value) / sales * 100:.1f}%"


def _row_specs(rep: Report) -> dict[str, list[dict]]:
    """Rows per block. A row may cover several groups (e.g. «2. Այլ մուտքեր»)."""
    present = set(rep.groups.index)

    def one(g: str) -> dict:
        m = C.GROUPS[g]
        return {"key": g, "label": m["label"], "icon": m["icon"], "alias": m["alias"], "code": m["pl"], "groups": [g]}

    specs = {"in": [
        {"key": "in_sales", "label": "1. Վաճառքից մուտքեր", "icon": "💳", "code": "",
         "alias": "Actual Sales Inflows — 100% բազա · POS · Ու սնունդ/Yandex · Glovo · Buy.am · կանխիկ վաճառք",
         "groups": C.SALES_GROUPS},
        {"key": "in_other", "label": "2. Այլ մուտքեր", "icon": "➕", "code": "",
         "alias": "Other non-sales inflows · հարկերի վերադարձ · այլ մուտքեր", "groups": C.OTHER_INFLOW_GROUPS},
    ]}
    if not any(g in present for g in C.OTHER_INFLOW_GROUPS):
        specs["in"] = specs["in"][:1]
    # operating expenses: biggest outflow first
    op = [g for g in C.GROUPS if g in present and C.GROUPS[g]["block"] == "op"]
    op.sort(key=lambda g: float(rep.groups.loc[g, "total"]))
    specs["op"] = [one(g) for g in op]
    for block in ("fin", "int", "unc"):
        keys = [g for g in C.GROUPS if g in present and C.GROUPS[g]["block"] == block]
        specs[block] = [one(g) for g in keys]
    return specs


def statement(rep: Report) -> None:
    open_set, more_set = _state(OPEN_KEY), _state(MORE_KEY)
    multi_bank = rep.accounts[rep.accounts["source"] == "bank"]["account"].nunique() > 1 if not rep.accounts.empty else False
    specs = _row_specs(rep)
    all_keys = [r["key"] for rows in specs.values() for r in rows]
    sales = _sum(rep, C.SALES_GROUPS)["total"]

    with st.container(horizontal=True, key="cf_tools"):
        st.button("⊕ Բացել բոլորը", key="cf_open_all", on_click=set_open, args=(all_keys,))
        st.button("⊖ Փակել բոլորը", key="cf_close_all", on_click=set_open, args=([],))

    with st.container(key="cftable"):
        st.markdown('<div class="cf-colhead cf-grid"><div>Հոդված / Խումբ</div>'
                    '<div style="text-align:right">Ընդամենը · 🏦 Բանկ · 💵 Դրամարկղ</div></div>', unsafe_allow_html=True)
        st.markdown(_line("cf-bal", "🏁 Սկզբնական մնացորդ", rep.opening), unsafe_allow_html=True)

        for block, title, sub in C.BLOCKS:
            rows = specs.get(block, [])
            if not rows:
                continue
            accent = BLOCK_ACCENT[block]
            st.markdown(f'<div class="cf-block blk-{block}"><span class="t">{esc(title)}</span>'
                        f'<span class="s">{esc(sub)}</span></div>', unsafe_allow_html=True)
            for spec in rows:
                d = _sum(rep, spec["groups"])
                pct = pct_of_sales(d["total"], sales) if block == "op" else ("100%" if spec["key"] == "in_sales" else "")
                _group_row(rep, spec, d, accent, pct, spec["key"] in open_set, more_set, multi_bank)
            sub_pct = pct_of_sales(rep.blocks[block]["total"], sales) if block == "op" else ""
            st.markdown(_line("cf-sub", esc(BLOCK_TOTAL_LABEL[block]), rep.blocks[block], pct=sub_pct),
                        unsafe_allow_html=True)
            if block == "op":
                op = {k: rep.blocks["in"][k] + rep.blocks["op"][k] for k in ("bank", "cash", "total")}
                st.markdown(_line("cf-total", "Գործառնական զուտ դրամական հոսք", op), unsafe_allow_html=True)

        net = {k: rep.closing_calc[k] - rep.opening[k] for k in ("bank", "cash", "total")}
        st.markdown(_line("cf-total", "Զուտ դրամական հոսք", net), unsafe_allow_html=True)
        st.markdown(_line("cf-bal", "Վերջնական մնացորդ (հաշվարկված)", rep.closing_calc), unsafe_allow_html=True)
        st.markdown(_line("cf-bal", "🏁 Վերջնական մնացորդ (քաղվածքներից)", rep.closing_stated), unsafe_allow_html=True)
        diff = rep.diff

        def chip(k: str, icon: str = "") -> str:
            ok = abs(diff[k]) < 1
            return (f'<span class="cf-check {"ok" if ok else "bad"}">{icon}'
                    f'{"Δ 0 ֏" if ok else "Δ " + fmt_amd(diff[k])}</span>')
        st.markdown(f'<div class="cf-bal cf-grid"><div class="cf-name">Հաշտեցում (քաղվածք − հաշվարկ)</div>'
                    f'<div class="cf-fig"><div class="cf-tot">{chip("total")}</div>'
                    f'<div class="cf-split">{chip("bank", "🏦 ")}{chip("cash", "💵 ")}</div></div></div>',
                    unsafe_allow_html=True)
    if sales > 0.5:
        st.caption("% = խմբի ելք ÷ վաճառքից մուտքեր (POS + առաքման հարթակներ + կանխիկ վաճառք)։ Ներքին տեղաշարժերը և "
                   "փոխառությունները չեն մտնում ո՛չ վաճառքի, ո՛չ ծախսերի մեջ։")


def _group_row(rep: Report, spec: dict, d: dict, accent: str, pct: str, is_open: bool, more_set: set,
               multi_bank: bool) -> None:
    key = spec["key"]
    code = f'<span class="code">{esc(spec["code"])}</span>' if spec["code"] else ""
    alias = f'<span class="al">· {esc(spec["alias"])}</span>' if spec["alias"] else ""
    name = (f'<span class="chev">▶</span>{code}<span class="nm">{spec["icon"]} {esc(spec["label"])}'
            f'<span class="cnt">{int(d["n"])}</span>{alias}</span>')
    html_row = (f'<div class="cf-row cf-grid{" open" if is_open else ""}" style="--accent:{accent}">'
                f'<div class="cf-name">{name}</div>{_amts(d, pct)}</div>')
    clickable(f"grp_{key}", html_row, toggle, (OPEN_KEY, key))
    if is_open:
        _group_detail(rep, key, spec["groups"], more_set, multi_bank)


def _group_detail(rep: Report, key: str, groups: list[str], more_set: set, multi_bank: bool) -> None:
    rows = rep.txns[rep.txns["group"].isin(groups)].copy()
    rows["_abs"] = rows["amount"].abs()
    rows = rows.sort_values("_abs", ascending=False)
    n = len(rows)
    show_all = key in more_set
    visible = rows if (n <= C.ROWS_PREVIEW or show_all) else rows.head(C.ROWS_PREVIEW)
    with st.container(key=f"cfdet_{key}"):
        if n == 0:
            st.markdown('<div class="cf-tx"><span class="why">Այս ժամանակաշրջանում գործարքներ չկան</span></div>',
                        unsafe_allow_html=True)
            return
        st.markdown(_detail_html(visible, groups[0], multi_bank, tag_groups=len(groups) > 1), unsafe_allow_html=True)
        if n > C.ROWS_PREVIEW:
            label = (f"▲ Սեղմել մինչև {C.ROWS_PREVIEW} տող (Collapse)" if show_all
                     else f"▼ Ցույց տալ բոլոր {n} տողերը (Show all {n} rows)")
            st.button(label, key=f"more_{key}", on_click=toggle, args=(MORE_KEY, key))


# ---------------------------------------------------------------------------
# Accounts summary
# ---------------------------------------------------------------------------
def accounts_table(rep: Report) -> None:
    acc = rep.accounts
    if acc.empty:
        st.info("Ընտրված ժամանակաշրջանում հաշիվներ չկան։")
        return
    head = ("<tr><th>Հաշիվ</th><th>Սկզբնական</th><th>Մուտք</th><th>Ելք</th><th>Վերջնական (հաշվ.)</th>"
            "<th>Վերջնական (քաղվածք)</th><th>Տարբերություն</th><th>Թերթեր</th></tr>")
    body = []
    for r in acc.itertuples(index=False):
        icon = "🏦" if r.source == "bank" else "💵"
        brand = C.BRANDS[r.brand]["label"]
        ok = abs(r.diff) < 1
        body.append(
            f"<tr><td>{icon} {esc(brand)} · {esc(r.account_tag)}</td><td>{fmt_amd(r.opening)}</td>"
            f"<td>{fmt_amd(r.inflow)}</td><td>{fmt_amd(r.outflow)}</td><td>{fmt_amd(r.closing_calc)}</td>"
            f"<td>{fmt_amd(r.closing_stated)}</td><td class='{'' if ok else 'neg'}'>{'✓' if ok else fmt_amd(r.diff)}</td>"
            f"<td style='color:#94A3B8'>{esc(r.sheets)}</td></tr>")
    st.markdown(f'<div class="tbl-wrap"><table class="pl">{head}{"".join(body)}</table></div>', unsafe_allow_html=True)
