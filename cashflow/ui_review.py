"""Page 2 — Ստուգում և Հաստատում (learn unknowns, audit, approve) and
Page 3 — Կանոնների բազա (rulebook manager)."""
from __future__ import annotations

import hashlib

import pandas as pd
import streamlit as st

from . import config as C
from .classifier import STARTER_RULES, STARTER_VERSION, classify, suggest_keyword, unrecognized_queue
from .report import Report, periods_label
from .rules_store import KINDS, MATCHES, SCOPES_BRAND, SCOPES_DIR, SCOPES_SRC, RulesStore
from .textnorm import norm, vendor_key
from .theme import esc, fmt_amd, heading

GROUP_KEYS = [g for g in C.GROUPS if g != C.UNCLASSIFIED]
INFLOW_KEYS = C.INFLOW_GROUPS + [g for g in GROUP_KEYS if g not in C.INFLOW_GROUPS]
_INFLOW_ONLY = ["sales", "tips", "other_income", "tax_refund", "loan_return_in"]
OUTFLOW_KEYS = [g for g in GROUP_KEYS if g not in _INFLOW_ONLY] + _INFLOW_ONLY
LABEL_OF = {g: C.group_option(g) for g in C.GROUPS}
KEY_OF = {v: k for k, v in LABEL_OF.items()}
SRC_LBL = {"any": "Բոլորը", "bank": "🏦 Բանկ", "cash": "💵 Դրամարկղ"}
DIR_LBL = {"any": "Երկուսն էլ", "in": "Մուտք", "out": "Ելք"}
BRAND_LBL = {"any": "Բոլոր բրենդները", C.BRAND_CHINA: "Չայնաթաուն", C.BRAND_NANI: "Նանի"}
KIND_LBL = {"vendor": "Մատակարար", "keyword": "Բանալի բառ", "gt": "ԳՏ կոդ", "fuzzy": "Մոտավոր (տառասխալներով)"}
MATCH_LBL = {"contains": "պարունակում է", "word": "բառասկիզբ", "exact": "ճշգրիտ"}
LAYER_LBL = {"override": "✍️ Ձեռքով", "user": "🧠 Ձեր կանոն", "starter": "⚙️ Մեկնարկային", "name": "👤 Անուն",
             "none": "❓ Չդասակարգված"}


def _toast(msg: str) -> None:
    st.session_state["_toast"] = msg


def show_toast() -> None:
    msg = st.session_state.pop("_toast", None)
    if msg:
        st.toast(msg, icon="✅")


def _h(*parts) -> str:
    return hashlib.sha1("|".join(map(str, parts)).encode("utf-8")).hexdigest()[:10]


# ---------------------------------------------------------------------------
# 1. Unrecognized queue
# ---------------------------------------------------------------------------
def _save_queue_item(store: RulesStore, h: str, vendor: str, purpose: str, fps: list[str], direction: str,
                     brands: str) -> None:
    ss = st.session_state
    group = ss.get(f"qg_{h}")
    if not group:
        ss[f"qerr_{h}"] = "Ընտրեք խումբը"
        return
    mode = ss.get(f"qm_{h}", "vendor" if vendor else "keyword")
    pattern = (ss.get(f"qp_{h}_{mode}") or "").strip()
    if not pattern:
        ss[f"qerr_{h}"] = "Լրացրեք օրինակը (մատակարար կամ բանալի բառ)"
        return
    brand = brands if (ss.get(f"qb_{h}") and brands in (C.BRAND_CHINA, C.BRAND_NANI)) else "any"
    store.upsert(mode, pattern, group, brand=brand, direction=direction, save=False,
                 note=f"Սովորել է ստուգման էջից · {purpose[:60]}")
    for fp in fps:
        store.set_override(fp, group, {"vendor": vendor, "purpose": purpose}, save=False)
    store.save("learn", f"{mode}:{pattern} → {group} ({len(fps)} rows)")  # local + GitHub + Dropbox
    ss.pop(f"qerr_{h}", None)
    ss.pop("_classified", None)  # re-classify on the rerun that follows this click: the item leaves the queue
    _toast(f"Պահպանված է՝ «{pattern}» → {C.group_label(group)}")


def unrecognized(store: RulesStore, txns: pd.DataFrame) -> None:
    q = unrecognized_queue(txns)
    n_in = int((q["direction"] == "in").sum()) if not q.empty else 0
    heading("1. Չճանաչված գործարքներ · Needs your input",
            f"{len(q)} խումբ · {int(q['rows'].sum()) if not q.empty else 0} տող · {n_in} մուտք · {len(q) - n_in} ելք")
    if q.empty:
        st.success("Բոլոր գործարքները դասակարգված են 🎉")
        return
    limit = st.session_state.get("q_limit", 20)
    for i, r in q.head(limit).iterrows():
        direction = r["direction"]
        h = _h(direction, vendor_key(r["vendor"]), norm(r["purpose"]))
        dir_tag = ('<span class="dir in">⬇ ՄՈՒՏՔ (Inflow)</span>' if direction == "in"
                   else '<span class="dir out">⬆ ԵԼՔ (Outflow)</span>')
        with st.container(key=f"q_{h}"):
            amt_cls = "neg" if r["total"] < 0 else "pos"
            src = " · ".join(SRC_LBL.get(s, s) for s in r["sources"].split(","))
            brands = ", ".join(C.BRANDS[b]["label"] for b in r["brand"].split(",") if b in C.BRANDS)
            st.markdown(
                f'<div class="q-head"><div>{dir_tag}<div class="q-who">{esc(r["vendor"] or "— առանց գործընկերոջ —")}</div>'
                f'<div class="q-why">{esc(r["purpose"] or "—")}</div>'
                f'<div class="q-meta">{int(r["rows"])} տող · {esc(src)} · {esc(brands)}</div></div>'
                f'<div class="q-amt {amt_cls}">{fmt_amd(r["total"])}</div></div>', unsafe_allow_html=True)
            c1, c2, c3 = st.columns([1.6, 1.6, 1], gap="small", vertical_alignment="bottom")
            with c1:
                st.selectbox("Մուտքի խումբ" if direction == "in" else "Ծախսի խումբ",
                             INFLOW_KEYS if direction == "in" else OUTFLOW_KEYS, index=None, key=f"qg_{h}",
                             format_func=C.group_option,
                             placeholder="Ընտրեք մուտքի խումբը…" if direction == "in" else "Ընտրեք ծախսի խումբը…")
                st.checkbox("Միայն այս բրենդի համար", key=f"qb_{h}", disabled="," in r["brand"])
            with c2:
                modes = ["vendor", "keyword"] if r["vendor"] else ["keyword"]
                mode = st.radio("Հիշել ըստ", modes, key=f"qm_{h}", horizontal=True,
                                format_func={"vendor": "Remember by Vendor", "keyword": "Remember by Keyword"}.get)
                default = r["vendor"] if mode == "vendor" else suggest_keyword(r["purpose"])
                st.text_input("Օրինակ", value=default, key=f"qp_{h}_{mode}", label_visibility="collapsed")
            with c3:
                st.button("💾 Save & Remember Forever", key=f"qs_{h}", type="primary", width="stretch",
                          on_click=_save_queue_item,
                          args=(store, h, r["vendor"], r["purpose"], list(r["fps"]), direction, r["brand"]))
            if st.session_state.get(f"qerr_{h}"):
                st.error(st.session_state[f"qerr_{h}"])
    if len(q) > limit:
        st.button(f"▼ Ցույց տալ ևս {min(20, len(q) - limit)} ({len(q) - limit} մնացել է)", key="q_more",
                  on_click=lambda: st.session_state.update(q_limit=limit + 20))


# ---------------------------------------------------------------------------
# 2. Audit table
# ---------------------------------------------------------------------------
def _apply_audit_edits(store: RulesStore, ed_key: str, meta: list[dict], all_txns: pd.DataFrame) -> None:
    ss = st.session_state
    edits = ss.get(ed_key, {}).get("edited_rows", {})
    remember = ss.get("audit_remember", True)
    n = 0
    for idx, change in edits.items():
        label = change.get("Խումբ")
        if label not in KEY_OF:
            continue
        g, m = KEY_OF[label], meta[int(idx)]
        store.set_override(m["fp"], g, {"vendor": m["vendor"], "purpose": m["purpose"]}, save=False)
        if remember:
            direction = "in" if m["amount"] > 0 else "out"
            vk = vendor_key(m["vendor"])
            same_vendor = all_txns[(all_txns["vendor"].map(vendor_key) == vk)
                                   & ((all_txns["amount"] > 0) == (direction == "in"))] if vk else all_txns.iloc[0:0]
            other_groups = set(same_vendor["group"]) - {C.UNCLASSIFIED, m["group"], g}
            if vk and not other_groups:
                store.upsert("vendor", m["vendor"], g, direction=direction, save=False, note="Ուղղվել է աուդիտի աղյուսակում")
            elif m["purpose"]:
                store.upsert("keyword", norm(m["purpose"]), g, direction=direction, save=False,
                             note="Ուղղվել է աուդիտի աղյուսակում (մատակարարն ունի տարբեր խմբեր)")
        n += 1
    if n:
        store.save("audit", f"{n} rows fixed")
        ss.pop("_classified", None)
        _toast(f"{n} տող ուղղվեց" + (" և կանոնների բազան թարմացվեց" if remember else ""))
    ss["audit_nonce"] = ss.get("audit_nonce", 0) + 1


def audit(store: RulesStore, txns: pd.DataFrame) -> None:
    heading("2. Ավտոմատ դասակարգվածների ստուգում", "փոխեք «Խումբ» սյունակը՝ ուղղումը անմիջապես պահպանվում է")
    if txns.empty:
        st.info("Գործարքներ չկան։")
        return
    f1, f2, f3, f4 = st.columns([2, 2, 1.2, 1.4], gap="small")
    q = f1.text_input("Որոնում", key="audit_q", placeholder="մատակարար, նպատակ, գումար…")
    gsel = f2.multiselect("Խումբ", list(C.GROUPS), key="audit_groups", format_func=C.group_option,
                          placeholder="Բոլոր խմբերը")
    src = f3.selectbox("Աղբյուր", ["any", "bank", "cash"], key="audit_src", format_func=SRC_LBL.get)
    layer = f4.selectbox("Դասակարգման հիմք", ["all"] + list(LAYER_LBL), key="audit_layer",
                         format_func=lambda k: "Բոլորը" if k == "all" else LAYER_LBL[k])
    v = txns.copy()
    if q:
        nq = norm(q)
        hay = (v["vendor"].fillna("") + " " + v["purpose"].fillna("") + " " + v["cls"].fillna("") + " "
               + v["amount"].abs().round(0).astype("int64").astype(str)).map(norm)
        v = v[hay.str.contains(nq, regex=False)]
    if gsel:
        v = v[v["group"].isin(gsel)]
    if src != "any":
        v = v[v["source"] == src]
    if layer != "all":
        v = v[v["layer"] == layer]
    v = v.sort_values(["date", "amount"]).reset_index(drop=True)
    meta = [{"fp": r.fingerprint, "vendor": r.vendor or "", "purpose": r.purpose or "", "amount": r.amount,
             "group": r.group} for r in v.itertuples(index=False)]
    view = pd.DataFrame({
        "Ամսաթիվ": v["date"].dt.date,
        "Աղբյուր": v.apply(lambda r: ("🏦 " + str(r["account_tag"])) if r["source"] == "bank" else "💵 Դրամարկղ", axis=1),
        "Վճարող / Շահառու": v["vendor"],
        "Նպատակ": v["purpose"],
        "Գումար": v["amount"],
        "Խումբ": v["group"].map(LABEL_OF),
        "Հիմք": v["layer"].map(LAYER_LBL) + " " + v["reason"].fillna(""),
    })
    st.checkbox("Ուղղելիս հիշել որպես մշտական կանոն (ըստ մատակարարի, իսկ եթե նա ունի տարբեր խմբեր՝ ըստ նպատակի)",
                value=True, key="audit_remember")
    ed_key = f"audit_{st.session_state.get('audit_nonce', 0)}"
    st.data_editor(
        view, key=ed_key, hide_index=True, width="stretch", height=min(560, 38 + 35 * max(len(view), 1)),
        disabled=[c for c in view.columns if c != "Խումբ"],
        column_config={
            "Ամսաթիվ": st.column_config.DateColumn(format="DD.MM.YYYY", width="small"),
            "Գումար": st.column_config.NumberColumn(format="%,.0f ֏", width="small"),
            "Խումբ": st.column_config.SelectboxColumn(options=[LABEL_OF[g] for g in C.GROUPS], required=True,
                                                      width="large"),
            "Նպատակ": st.column_config.TextColumn(width="large"),
        },
        on_change=_apply_audit_edits, args=(store, ed_key, meta, txns))
    st.caption(f"{len(view)} տող · {fmt_amd(v['amount'].sum())} զուտ")


# ---------------------------------------------------------------------------
# 3. Final approval
# ---------------------------------------------------------------------------
def approval(store: RulesStore, rep: Report) -> None:
    heading("3. Վերջնական հաստատում", f"{C.BRANDS[rep.brand]['label']} · {periods_label(rep.periods)}")
    prev = store.approval_for(rep.brand, rep.periods)
    if prev:
        st.markdown(f'<span class="approved">✅ Հաստատված է՝ {esc(prev["at"])} · {prev["rows"]} տող</span>',
                    unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Գործարքներ", f"{len(rep.txns):,}")
    auto = int((rep.txns["layer"].isin(["starter", "user", "name"])).sum()) if not rep.txns.empty else 0
    c2.metric("Ավտոմատ", f"{auto:,}")
    c3.metric("Չդասակարգված", f"{rep.n_unclassified:,}")
    c4.metric("Հաշտեցում", "✓" if rep.reconciled else fmt_amd(rep.diff["total"]))
    force = True
    if rep.n_unclassified:
        force = st.checkbox(f"Հաստատել չնայած {rep.n_unclassified} չդասակարգված տողին", key="approve_force")
    note = st.text_input("Մեկնաբանություն (ոչ պարտադիր)", key="approve_note")
    if st.button("✅ Հաստատել (Final Approve)", type="primary", disabled=not force, key="approve_btn"):
        store.record_approval(rep.brand, rep.periods, len(rep.txns), rep.n_unclassified, rep.totals_snapshot(), note)
        st.success("Հաշվետվությունը հաստատված է և պահպանված է աուդիտի մատյանում։")
        st.rerun()


def durability_note(store: RulesStore) -> None:
    if not store.durable:
        st.warning("⚠️ Մշտական պահոցը միացված չէ․ Streamlit Cloud-ի վերագործարկումից հետո սովորեցրած կանոնները կկորչեն։ "
                   "Ավելացրեք GITHUB_TOKEN և GITHUB_REPO (կամ Dropbox) secrets-ում։")


def render_review(store: RulesStore, rep: Report, all_txns: pd.DataFrame) -> None:
    show_toast()
    durability_note(store)
    scope = st.segmented_control("Շրջանակ", ["sel", "all"], default="sel", key="review_scope",
                                 format_func={"sel": "Ընտրված բրենդ և ժամանակաշրջան",
                                              "all": "Ամբողջ ֆայլը"}.get, label_visibility="collapsed") or "sel"
    txns = rep.txns if scope == "sel" else all_txns
    unrecognized(store, txns)
    audit(store, txns)
    approval(store, rep)


# ---------------------------------------------------------------------------
# Page 3 — Rulebook
# ---------------------------------------------------------------------------
RB_COLS = {
    "active": "Ակտիվ", "kind": "Տեսակ", "pattern": "Օրինակ (a|b|c)", "group": "Խումբ", "match": "Համընկնում",
    "brand": "Բրենդ", "direction": "Ուղղություն", "source": "Աղբյուր", "priority": "Առաջնահերթություն",
    "note": "Նշում", "origin": "Ծագում", "id": "ID",
}


def _rb_to_view(df: pd.DataFrame) -> pd.DataFrame:
    v = df[list(RB_COLS)].copy()
    v["kind"] = v["kind"].map(KIND_LBL)
    v["group"] = v["group"].map(LABEL_OF)
    v["match"] = v["match"].map(MATCH_LBL)
    v["brand"] = v["brand"].map(BRAND_LBL)
    v["direction"] = v["direction"].map(DIR_LBL)
    v["source"] = v["source"].map(SRC_LBL)
    v["origin"] = v["origin"].map({"user": "🧠 Ձեր", "starter": "⚙️ Մեկնարկային"})
    return v.rename(columns=RB_COLS)


def _inv(d: dict) -> dict:
    return {v: k for k, v in d.items()}


def _rb_from_view(v: pd.DataFrame) -> list[dict]:
    df = v.rename(columns=_inv(RB_COLS))
    maps = {"kind": _inv(KIND_LBL), "group": KEY_OF, "match": _inv(MATCH_LBL), "brand": _inv(BRAND_LBL),
            "direction": _inv(DIR_LBL), "source": _inv(SRC_LBL),
            "origin": {"🧠 Ձեր": "user", "⚙️ Մեկնարկային": "starter"}}
    out = []
    for rec in df.to_dict("records"):
        for col, m in maps.items():
            rec[col] = m.get(rec.get(col), rec.get(col))
        rec = {k: (None if (isinstance(val, float) and pd.isna(val)) else val) for k, val in rec.items()}
        if rec.get("active") is None:
            rec["active"] = True
        out.append(rec)
    return out


def render_rulebook(store: RulesStore, sample_txns: pd.DataFrame) -> None:
    show_toast()
    durability_note(store)
    df = store.to_frame()
    n_user = int((df["origin"] == "user").sum()) if not df.empty else 0
    heading("Կանոնների բազա", f"{len(df)} կանոն · {n_user} ձեր սովորեցրած · {len(store.overrides)} ձեռքով ուղղված տող")

    f1, f2, f3 = st.columns([2, 2, 1.2])
    q = f1.text_input("Որոնում", key="rb_q", placeholder="օրինակ, նշում…")
    gsel = f2.multiselect("Խումբ", list(C.GROUPS), key="rb_groups", format_func=C.group_option, placeholder="Բոլոր խմբերը")
    origin = f3.selectbox("Ծագում", ["all", "user", "starter"], key="rb_origin",
                          format_func={"all": "Բոլորը", "user": "🧠 Ձեր", "starter": "⚙️ Մեկնարկային"}.get)
    v = df.copy()
    if q:
        nq = norm(q)
        v = v[(v["pattern"].map(norm) + " " + v["note"].map(norm)).str.contains(nq, regex=False)]
    if gsel:
        v = v[v["group"].isin(gsel)]
    if origin != "all":
        v = v[v["origin"] == origin]
    v = v.sort_values(["priority", "group"]).reset_index(drop=True)
    view_ids = set(v["id"])

    edited = st.data_editor(
        _rb_to_view(v), key=f"rb_editor_{store.version}", num_rows="dynamic", hide_index=True, width="stretch",
        height=min(620, 38 + 35 * max(len(v) + 1, 2)),
        column_config={
            RB_COLS["active"]: st.column_config.CheckboxColumn(width="small", default=True),
            RB_COLS["kind"]: st.column_config.SelectboxColumn(options=[KIND_LBL[k] for k in KINDS], default=KIND_LBL["keyword"], required=True),
            RB_COLS["pattern"]: st.column_config.TextColumn(width="large", required=True),
            RB_COLS["group"]: st.column_config.SelectboxColumn(options=[LABEL_OF[g] for g in GROUP_KEYS], width="large", required=True),
            RB_COLS["match"]: st.column_config.SelectboxColumn(options=[MATCH_LBL[m] for m in MATCHES], default=MATCH_LBL["contains"]),
            RB_COLS["brand"]: st.column_config.SelectboxColumn(options=[BRAND_LBL[b] for b in SCOPES_BRAND], default=BRAND_LBL["any"]),
            RB_COLS["direction"]: st.column_config.SelectboxColumn(options=[DIR_LBL[d] for d in SCOPES_DIR], default=DIR_LBL["any"]),
            RB_COLS["source"]: st.column_config.SelectboxColumn(options=[SRC_LBL[s] for s in SCOPES_SRC], default=SRC_LBL["any"]),
            RB_COLS["priority"]: st.column_config.NumberColumn(min_value=0, max_value=999, step=1, default=10, width="small"),
            RB_COLS["origin"]: st.column_config.TextColumn(disabled=True, width="small"),
            RB_COLS["id"]: st.column_config.TextColumn(disabled=True, width="small"),
        })
    st.caption("Ավելի փոքր առաջնահերթությունը ստուգվում է առաջինը (ձեր կանոնները՝ 10, մեկնարկայինները՝ 90–310)։ "
               "Մի քանի տարբերակ գրեք «|» նշանով։ Ջնջելու համար ընտրեք տողը և սեղմեք 🗑։")
    b1, b2, b3 = st.columns([1.2, 1.2, 1.4])
    if b1.button("💾 Պահպանել փոփոխությունները", type="primary", key="rb_save", width="stretch"):
        kept = [r for r in store.rules if r["id"] not in view_ids]
        store.replace_all(kept + _rb_from_view(edited), action="rulebook-edit")
        _toast("Կանոնների բազան պահպանված է")
        st.rerun()
    with b2:
        d1, d2 = st.columns(2, gap="small")
        d1.download_button("⬇️ .xlsx", store.export_xlsx(), file_name="cashflow_rules_backup.xlsx", width="stretch",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="rb_dl_xlsx")
        d2.download_button("⬇️ .json", store.export_json(), file_name="learned_rules.json", width="stretch",
                           mime="application/json", key="rb_dl_json")
    if b3.button("↺ Վերականգնել մեկնարկային կանոնները", key="rb_restore", width="stretch"):
        n = store.seed_starters(STARTER_RULES, force=True, version=STARTER_VERSION)
        _toast(f"Վերականգնվել է {n} մեկնարկային կանոն")
        st.rerun()

    with st.expander("⬆️ Ներմուծել կանոններ (.json կամ .xlsx)"):
        up = st.file_uploader("Կանոնների ֆայլ", type=["xlsx", "json"], key="rb_import_file")
        mode = st.radio("Ռեժիմ", ["merge", "replace"], horizontal=True, key="rb_import_mode",
                        format_func={"merge": "Միավորել (ըստ ID)", "replace": "Փոխարինել ամբողջը"}.get)
        if up is not None and st.button("Ներմուծել", key="rb_import_btn"):
            try:
                n = (store.import_json(up.getvalue(), mode) if up.name.lower().endswith(".json")
                     else store.import_xlsx(up.getvalue(), mode))
                st.session_state.pop("_classified", None)
                _toast(f"Ներմուծվել է {n} կանոն")
                st.rerun()
            except Exception as exc:
                st.error(f"Ֆայլը չհաջողվեց կարդալ՝ {exc}")

    with st.expander("🧪 Փորձարկել դասակարգումը"):
        t1, t2 = st.columns(2)
        vendor = t1.text_input("Վճարող / Շահառու", key="rb_t_vendor")
        purpose = t2.text_input("Նպատակ / Գործարքի անվանում", key="rb_t_purpose")
        t3, t4, t5 = st.columns(3)
        direction = t3.selectbox("Ուղղություն", ["out", "in"], format_func=DIR_LBL.get, key="rb_t_dir")
        source = t4.selectbox("Աղբյուր", ["bank", "cash"], format_func=SRC_LBL.get, key="rb_t_src")
        brand = t5.selectbox("Բրենդ", [C.BRAND_CHINA, C.BRAND_NANI], format_func=BRAND_LBL.get, key="rb_t_brand")
        if vendor or purpose:
            one = pd.DataFrame([{"brand": brand, "source": source, "vendor": vendor, "purpose": purpose, "cls": "",
                                 "gt": "", "amount": 1.0 if direction == "in" else -1.0, "fingerprint": "test"}])
            res = classify(one, store.rules, {}).iloc[0]
            st.markdown(f"**{C.group_option(res['group'])}** · {LAYER_LBL.get(res['layer'], '')} {res['reason']}")

    with st.expander("🗂 Պահեստավորում և աուդիտի մատյան"):
        st.caption(f"JSON՝ `{store.json_path}` · SQLite՝ `{store.db_path}` · թարմացվել է՝ {store.updated_at or '—'}")
        st.caption(f"Բեռնվել է՝ {store.loaded_from}")
        for line in store.sync_status():
            st.caption("☁️ " + line)
        durability_note(store)
        st.dataframe(store.changelog(), hide_index=True, width="stretch", height=240)
        if store.approvals:
            st.dataframe(pd.DataFrame(store.approvals)[["at", "brand", "periods", "rows", "unclassified", "note"]],
                         hide_index=True, width="stretch")
