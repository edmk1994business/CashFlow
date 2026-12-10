"""Page 1 — Դրամական հոսքերի հաշվետվություն (clickable group accordions, >15 rows smart collapse)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from . import config as C
from .report import Report
from .theme import card_grid, clickable, esc, fmt_amd, go_nav, heading, kpi_card

OPEN_KEY, MORE_KEY = "cf_open", "cf_more"
BLOCK_ACCENT = {"in": "#16A34A", "op": "var(--brand)", "fin": "#6366F1", "int": "#0EA5E9", "unc": "#F59E0B"}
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
def _amt(v: float, label: str, tot: bool = False) -> str:
    cls = "zero" if abs(v) < 0.5 else ("neg" if v < 0 else "pos" if tot else "")
    return f'<div class="cf-amt{" tot" if tot else ""} {cls}" data-l="{esc(label)}">{fmt_amd(v, dash_zero=True)}</div>'


def _amts(d: dict) -> str:
    return _amt(d["bank"], "Բանկ") + _amt(d["cash"], "Դրամարկղ") + _amt(d["total"], "Ընդամենը", tot=True)


def _line(cls: str, name_html: str, d: dict, extra_style: str = "") -> str:
    return f'<div class="{cls} cf-grid" style="{extra_style}"><div class="cf-name">{name_html}</div>{_amts(d)}</div>'


def _src_pill(rec, multi_bank: bool) -> str:
    if rec.source == "cash":
        return '<span class="src cash">💵 Դրամարկղ</span>'
    tag = f" · {esc(rec.account_tag)}" if multi_bank else ""
    return f'<span class="src bank">🏦 Բանկ{tag}</span>'


def _detail_html(rows: pd.DataFrame, group: str, multi_bank: bool) -> str:
    parts = ['<div class="cf-det hd"><div>Վճարող / Շահառու</div><div>Աղբյուր</div><div>Ամսաթիվ</div>'
             '<div>Նպատակ</div><div style="text-align:right">Գումար</div></div>']
    for rec in rows.itertuples(index=False):
        who = rec.vendor or rec.purpose or "—"
        why = rec.purpose if rec.vendor else (rec.cls or "")
        when = rec.date.strftime("%d.%m.%Y") if pd.notna(rec.date) else "—"
        cls = "neg" if rec.amount < 0 else "pos"
        refund = '<span class="tag-refund">Հարկերի վերադարձ</span>' if group == "taxes" and rec.amount > 0 else ""
        title = esc(f"{rec.sheet} · տող {rec.row} · {rec.reason or 'առանց կանոնի'}")
        parts.append(
            f'<div class="cf-det" title="{title}"><div class="who">{esc(who)}{refund}</div>{_src_pill(rec, multi_bank)}'
            f'<div class="when">{when}</div><div class="why">{esc(why)}</div>'
            f'<div class="amt {cls}">{fmt_amd(rec.amount)}</div></div>')
    return "".join(parts)


# ---------------------------------------------------------------------------
# KPIs
# ---------------------------------------------------------------------------
def _card(html: str) -> None:
    """One container per card so the wrapping grid can size each card (P&L pattern)."""
    with st.container():
        st.markdown(html, unsafe_allow_html=True)


def kpis(rep: Report) -> None:
    op_in, op_out = rep.blocks.get("in", {"total": 0}), rep.blocks.get("op", {"total": 0})
    net = rep.closing_calc["total"] - rep.opening["total"]
    rec_pill = ('<span class="pill good">✓ Հաշտեցված է</span>' if rep.reconciled
                else f'<span class="pill bad">Δ {fmt_amd(rep.diff["total"])}</span>')

    def foot(d: dict) -> str:
        return (f'<span class="prev">🏦 {fmt_amd(d["bank"])}</span>'
                f'<span class="prev">💵 {fmt_amd(d["cash"])}</span>')

    with card_grid("kpi"):
        _card(kpi_card("Սկզբնական մնացորդ", rep.opening["total"], variant="hero", foot=foot(rep.opening)))
        _card(kpi_card("Գործառնական մուտքեր", op_in["total"], "#16A34A", foot=foot(op_in)))
        _card(kpi_card("Գործառնական ելքեր", op_out["total"], "#F59E0B", foot=foot(op_out)))
        _card(kpi_card("Վերջնական մնացորդ", rep.closing_stated["total"], "#6366F1",
                             foot=foot(rep.closing_stated) + rec_pill))
        loss = " loss" if net < 0 else ""
        _card(
            f'<div class="kpi net{loss}"><span class="goal-tag">Զուտ դրամական հոսք</span>'
            f'<div class="lbl"><span>Մնացորդի փոփոխություն ժամանակաշրջանում</span></div>'
            f'<div class="val">{fmt_amd(net, sign=True)}</div>'
            f'<div class="foot"><span class="prev">Գործառնական՝ {fmt_amd(op_in["total"] + op_out["total"], sign=True)} · '
            f'Ֆինանսավորում/CapEx՝ {fmt_amd(rep.blocks.get("fin", {"total": 0})["total"], sign=True)}</span></div></div>')
    if rep.n_unclassified:
        with st.container(key="spotlight"):
            st.button(f"❓ {rep.n_unclassified} չդասակարգված գործարք · անցնել ստուգման →", key="go_review",
                      on_click=go_nav, args=("review",))


# ---------------------------------------------------------------------------
# Statement with accordions
# ---------------------------------------------------------------------------
def statement(rep: Report) -> None:
    open_set, more_set = _state(OPEN_KEY), _state(MORE_KEY)
    multi_bank = rep.accounts[rep.accounts["source"] == "bank"]["account"].nunique() > 1 if not rep.accounts.empty else False
    present = [g for g in C.GROUPS if g in rep.groups.index]

    with st.container(horizontal=True, key="cf_tools"):
        st.button("⊕ Բացել բոլորը", key="cf_open_all", on_click=set_open, args=(present,))
        st.button("⊖ Փակել բոլորը", key="cf_close_all", on_click=set_open, args=([],))

    with st.container(key="cftable"):
        st.markdown('<div class="cf-colhead cf-grid"><div>Հոդված / Խումբ</div><div>Բանկ</div><div>Դրամարկղ</div>'
                    '<div>Ընդամենը</div></div>', unsafe_allow_html=True)
        st.markdown(_line("cf-bal", "🏁 Սկզբնական մնացորդ", rep.opening), unsafe_allow_html=True)

        for block, title, sub in C.BLOCKS:
            keys = [g for g in present if C.GROUPS[g]["block"] == block]
            if not keys:
                continue
            accent = BLOCK_ACCENT[block]
            st.markdown(f'<div class="cf-block"><span class="t">{esc(title)}</span><span class="s">{esc(sub)}</span></div>',
                        unsafe_allow_html=True)
            for g in keys:
                meta, row = C.GROUPS[g], rep.groups.loc[g]
                is_open = g in open_set
                code = f'<span class="code">{esc(meta["pl"])}</span>' if meta["pl"] else ""
                alias = f'<span class="al">· {esc(meta["alias"])}</span>' if meta["alias"] else ""
                name = (f'<span class="chev">▶</span>{code}<span class="nm">{meta["icon"]} {esc(meta["label"])}{alias}</span>'
                        f'<span class="cnt">{int(row["n"])}</span>')
                html_row = (f'<div class="cf-row cf-grid{" open" if is_open else ""}" style="--accent:{accent}">'
                            f'<div class="cf-name">{name}</div>{_amts(row)}</div>')
                clickable(f"grp_{g}", html_row, toggle, (OPEN_KEY, g))
                if is_open:
                    _group_detail(rep, g, more_set, multi_bank)
            st.markdown(_line("cf-sub", esc(BLOCK_TOTAL_LABEL[block]), rep.blocks[block]), unsafe_allow_html=True)
            if block == "op":
                op = {k: rep.blocks["in"][k] + rep.blocks["op"][k] for k in ("bank", "cash", "total")}
                st.markdown(_line("cf-total", "Գործառնական զուտ դրամական հոսք", op), unsafe_allow_html=True)

        net = {k: rep.closing_calc[k] - rep.opening[k] for k in ("bank", "cash", "total")}
        st.markdown(_line("cf-total", "Զուտ դրամական հոսք", net), unsafe_allow_html=True)
        st.markdown(_line("cf-bal", "Վերջնական մնացորդ (հաշվարկված)", rep.closing_calc), unsafe_allow_html=True)
        st.markdown(_line("cf-bal", "🏁 Վերջնական մնացորդ (քաղվածքներից)", rep.closing_stated), unsafe_allow_html=True)
        diff = rep.diff
        cells = "".join(
            f'<div class="cf-amt"><span class="cf-check {"ok" if abs(diff[k]) < 1 else "bad"}">'
            f'{"✓ 0 ֏" if abs(diff[k]) < 1 else "Δ " + fmt_amd(diff[k])}</span></div>' for k in ("bank", "cash", "total"))
        st.markdown(f'<div class="cf-bal cf-grid"><div class="cf-name">Հաշտեցում (քաղվածք − հաշվարկ)</div>{cells}</div>',
                    unsafe_allow_html=True)


def _group_detail(rep: Report, g: str, more_set: set, multi_bank: bool) -> None:
    rows = rep.txns[rep.txns["group"] == g].copy()
    rows["_abs"] = rows["amount"].abs()
    rows = rows.sort_values("_abs", ascending=False)
    n = len(rows)
    show_all = g in more_set
    visible = rows if (n <= C.ROWS_PREVIEW or show_all) else rows.head(C.ROWS_PREVIEW)
    with st.container(key=f"cfdet_{g}"):
        st.markdown(_detail_html(visible, g, multi_bank), unsafe_allow_html=True)
        if n > C.ROWS_PREVIEW:
            label = (f"▲ Սեղմել մինչև {C.ROWS_PREVIEW} տող (Collapse)" if show_all
                     else f"▼ Ցույց տալ բոլոր {n} տողերը (Show all {n} rows)")
            st.button(label, key=f"more_{g}", on_click=toggle, args=(MORE_KEY, g))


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
