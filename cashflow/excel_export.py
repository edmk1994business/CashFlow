"""Formatted .xlsx export: statement with collapsible group outlines, transactions, accounts, unknowns."""
from __future__ import annotations

import io

import pandas as pd

from . import config as C
from .classifier import unrecognized_queue
from .report import Report, periods_label

AMD = '#,##0 "֏";[Red]-#,##0 "֏";"—"'


def report_xlsx(rep: Report) -> bytes:
    b = C.BRANDS[rep.brand]
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="xlsxwriter") as xw:
        wb = xw.book
        f = {
            "title": wb.add_format({"bold": True, "font_size": 15, "font_color": b["primary_dark"]}),
            "sub": wb.add_format({"italic": True, "font_color": "#64748B"}),
            "head": wb.add_format({"bold": True, "bg_color": b["soft"], "font_color": b["primary_dark"], "border": 1,
                                   "border_color": "#E2E8F0", "align": "center", "valign": "vcenter"}),
            "block": wb.add_format({"bold": True, "font_color": "#0F172A", "bg_color": "#F1F5F9", "font_size": 10}),
            "grp": wb.add_format({"bold": True}),
            "grp_n": wb.add_format({"bold": True, "num_format": AMD}),
            "det": wb.add_format({"font_color": "#334155", "indent": 2}),
            "det_n": wb.add_format({"num_format": AMD, "font_color": "#334155"}),
            "det_d": wb.add_format({"num_format": "dd.mm.yyyy", "font_color": "#64748B"}),
            "sub_l": wb.add_format({"bold": True, "top": 1, "border_color": "#CBD5E1", "bg_color": "#F8FAFC"}),
            "sub_n": wb.add_format({"bold": True, "top": 1, "border_color": "#CBD5E1", "bg_color": "#F8FAFC", "num_format": AMD}),
            "tot_l": wb.add_format({"bold": True, "bg_color": b["soft"], "top": 2, "border_color": b["primary"]}),
            "tot_n": wb.add_format({"bold": True, "bg_color": b["soft"], "top": 2, "border_color": b["primary"], "num_format": AMD}),
            "ok": wb.add_format({"bold": True, "font_color": "#15803D", "num_format": AMD}),
            "bad": wb.add_format({"bold": True, "font_color": "#B91C1C", "num_format": AMD}),
        }
        ws = wb.add_worksheet("Դրամական հոսքեր")
        ws.write(0, 0, f"{b['label']} · Դրամական հոսքերի հաշվետվություն", f["title"])
        ws.write(1, 0, f"{periods_label(rep.periods)} · ՀՀ դրամ · {len(rep.txns)} գործարք", f["sub"])
        heads = ["Հոդված / Խումբ", "Ամսաթիվ", "Նպատակ", "Աղբյուր", "Բանկ", "Դրամարկղ", "Ընդամենը"]
        for c, h in enumerate(heads):
            ws.write(3, c, h, f["head"])
        r = 4

        def line(label, d, lf, nf, level=0):
            nonlocal r
            ws.write(r, 0, label, lf)
            for c, k in zip((4, 5, 6), ("bank", "cash", "total")):
                ws.write_number(r, c, d[k], nf)
            if level:
                ws.set_row(r, None, None, {"level": level, "hidden": True})
            r += 1

        line("Սկզբնական մնացորդ", rep.opening, f["tot_l"], f["tot_n"])
        for block, title, _ in C.BLOCKS:
            keys = [g for g in C.GROUPS if g in rep.groups.index and C.GROUPS[g]["block"] == block]
            if not keys:
                continue
            ws.write(r, 0, title, f["block"])
            for c in range(1, 7):
                ws.write_blank(r, c, None, f["block"])
            r += 1
            for g in keys:
                meta = C.GROUPS[g]
                code = f"{meta['pl']}. " if meta["pl"] else ""
                line(f"{code}{meta['label']}  ({int(rep.groups.loc[g, 'n'])})", rep.groups.loc[g], f["grp"], f["grp_n"])
                rows = rep.txns[rep.txns["group"] == g].assign(_a=lambda x: x["amount"].abs()).sort_values("_a", ascending=False)
                for t in rows.itertuples(index=False):
                    ws.write(r, 0, t.vendor or t.purpose, f["det"])
                    if pd.notna(t.date):
                        ws.write_datetime(r, 1, t.date.to_pydatetime(), f["det_d"])
                    ws.write(r, 2, t.purpose if t.vendor else (t.cls or ""), f["det"])
                    ws.write(r, 3, "Դրամարկղ" if t.source == "cash" else f"Բանկ · {t.account_tag}", f["det"])
                    ws.write_number(r, 4 if t.source == "bank" else 5, t.amount, f["det_n"])
                    ws.write_number(r, 6, t.amount, f["det_n"])
                    ws.set_row(r, None, None, {"level": 1, "hidden": True})
                    r += 1
            line(C.BLOCK_TOTAL_LABEL[block], rep.blocks[block], f["sub_l"], f["sub_n"])
            if block == "op":
                op = {k: rep.blocks["in"][k] + rep.blocks["op"][k] for k in ("bank", "cash", "total")}
                line("Գործառնական զուտ դրամական հոսք", op, f["tot_l"], f["tot_n"])
        net = {k: rep.closing_calc[k] - rep.opening[k] for k in ("bank", "cash", "total")}
        line("Զուտ դրամական հոսք", net, f["tot_l"], f["tot_n"])
        line("Վերջնական մնացորդ (հաշվարկված)", rep.closing_calc, f["sub_l"], f["sub_n"])
        line("Վերջնական մնացորդ (քաղվածքներից)", rep.closing_stated, f["tot_l"], f["tot_n"])
        ws.write(r, 0, "Հաշտեցում (քաղվածք − հաշվարկ)", f["grp"])
        for c, k in zip((4, 5, 6), ("bank", "cash", "total")):
            ws.write_number(r, c, rep.diff[k], f["ok"] if abs(rep.diff[k]) < 1 else f["bad"])
        ws.set_column(0, 0, 52)
        ws.set_column(1, 1, 12)
        ws.set_column(2, 2, 40)
        ws.set_column(3, 3, 20)
        ws.set_column(4, 6, 17)
        ws.outline_settings(True, False, True, False)
        ws.freeze_panes(4, 1)
        ws.write(r + 2, 0, "Սեղմեք ձախ կողմի «+» նշանը՝ խմբի գործարքները բացելու համար։", f["sub"])

        # Transactions
        t = rep.txns.copy()
        if not t.empty:
            out = pd.DataFrame({
                "Բրենդ": t["brand"].map(lambda k: C.BRANDS[k]["label"]), "Ամիս": t["period"],
                "Ամսաթիվ": t["date"].dt.date, "Աղբյուր": t["source"].map({"bank": "Բանկ", "cash": "Դրամարկղ"}),
                "Հաշիվ": t["account_tag"], "Վճարող/Շահառու": t["vendor"], "Նպատակ": t["purpose"],
                "Գործարքի դաս": t["cls"], "ԳՏ": t["gt"], "Մուտք": t["inflow"], "Ելք": t["outflow"],
                "Գումար (±)": t["amount"], "Խումբ": t["group"].map(C.group_label),
                "P&L կոդ": t["group"].map(lambda g: C.GROUPS[g]["pl"]), "Հիմք": t["reason"], "Թերթ": t["sheet"],
                "Տող": t["row"],
            })
            out.to_excel(xw, sheet_name="Գործարքներ", index=False)
            ws2 = xw.sheets["Գործարքներ"]
            ws2.set_column(0, 4, 13)
            ws2.set_column(5, 6, 34)
            ws2.set_column(7, 8, 12)
            ws2.set_column(9, 11, 15, wb.add_format({"num_format": AMD}))
            ws2.set_column(12, 16, 22)
            ws2.autofilter(0, 0, len(out), len(out.columns) - 1)
            ws2.freeze_panes(1, 0)
        # Accounts
        if not rep.accounts.empty:
            a = rep.accounts.copy()
            a["brand"] = a["brand"].map(lambda k: C.BRANDS[k]["label"])
            a = a.rename(columns={"brand": "Բրենդ", "source": "Աղբյուր", "account": "Հաշիվ", "account_tag": "Պիտակ",
                                  "opening": "Սկզբնական", "inflow": "Մուտք", "outflow": "Ելք",
                                  "closing_calc": "Վերջնական (հաշվ.)", "closing_stated": "Վերջնական (քաղվածք)",
                                  "diff": "Տարբերություն", "sheets": "Թերթեր"})
            a.to_excel(xw, sheet_name="Հաշիվներ", index=False)
            ws3 = xw.sheets["Հաշիվներ"]
            ws3.set_column(0, 3, 18)
            ws3.set_column(4, 9, 17, wb.add_format({"num_format": AMD}))
            ws3.set_column(10, 10, 50)
        q = unrecognized_queue(rep.txns)
        if not q.empty:
            q[["vendor", "purpose", "rows", "total"]].rename(columns={
                "vendor": "Վճարող/Շահառու", "purpose": "Նպատակ", "rows": "Տողեր", "total": "Գումար"}).to_excel(
                xw, sheet_name="Չդասակարգված", index=False)
            xw.sheets["Չդասակարգված"].set_column(0, 1, 40)
    return buf.getvalue()
