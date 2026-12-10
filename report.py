"""Cash-flow statement engine: filters, group totals per column, balances and reconciliation.

Sign convention: every transaction carries a signed amount from its own account's point of view
(Մուտք − Ելք). Group totals are therefore net flows: inflows positive, outflows negative, and a tax
refund inside «Հարկեր» reduces that group's outflow. Internal transfers show up in both columns
(e.g. Բանկ +X / Դրամարկղ −X) and net to ~0 in «Ընդամենը».

    Opening + Σ(all groups incl. internal) = Closing     (per column, to the dram)
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from . import config as C
from .parser import period_label


def brand_mask(df: pd.DataFrame, brand: str) -> pd.Series:
    return pd.Series(True, index=df.index) if brand == C.BRAND_ALL else (df["brand"] == brand)


def select(cdf: pd.DataFrame, brand: str, periods: list[str]) -> pd.DataFrame:
    if cdf.empty:
        return cdf
    return cdf[brand_mask(cdf, brand) & cdf["period"].isin(periods)].copy()


def periods_label(periods: list[str]) -> str:
    if not periods:
        return "—"
    if len(periods) == 1:
        return period_label(periods[0])
    a, b = period_label(periods[0]).split(" "), period_label(periods[-1]).split(" ")
    if a[1] == b[1]:
        return f"{a[0]} – {b[0]} {a[1]}"
    return f"{' '.join(a)} – {' '.join(b)}"


@dataclass
class Report:
    brand: str
    periods: list[str]
    txns: pd.DataFrame
    groups: pd.DataFrame            # index group key; columns bank, cash, total, n
    accounts: pd.DataFrame          # per account opening/in/out/closing
    opening: dict = field(default_factory=dict)       # bank / cash / total
    closing_calc: dict = field(default_factory=dict)
    closing_stated: dict = field(default_factory=dict)
    blocks: dict = field(default_factory=dict)        # block → {bank, cash, total}

    @property
    def diff(self) -> dict:
        return {k: self.closing_stated[k] - self.closing_calc[k] for k in ("bank", "cash", "total")}

    @property
    def reconciled(self) -> bool:
        return all(abs(v) < 1 for v in self.diff.values())

    @property
    def n_unclassified(self) -> int:
        return int((self.txns["group"] == C.UNCLASSIFIED).sum()) if not self.txns.empty else 0

    def totals_snapshot(self) -> dict:
        snap = {"opening": self.opening["total"], "closing": self.closing_stated["total"]}
        for g, r in self.groups.iterrows():
            snap[g] = round(float(r["total"]), 2)
        return snap


def _cols(sub: pd.DataFrame) -> dict:
    bank = float(sub.loc[sub["source"] == "bank", "amount"].sum()) if not sub.empty else 0.0
    cash = float(sub.loc[sub["source"] == "cash", "amount"].sum()) if not sub.empty else 0.0
    return {"bank": bank, "cash": cash, "total": bank + cash}


def account_balances(balances: pd.DataFrame, brand: str, periods: list[str]) -> pd.DataFrame:
    """Per account: opening of its first sheet in range, closing of its last sheet (multi-bank aware)."""
    if balances.empty:
        return pd.DataFrame(columns=["brand", "source", "account", "account_tag", "opening", "inflow", "outflow",
                                     "closing_calc", "closing_stated", "diff", "sheets"])
    b = balances[brand_mask(balances, brand) & balances["period"].isin(periods)]
    rows = []
    for (br, src, acct), g in b.groupby(["brand", "source", "account"], sort=False):
        per = g.groupby("period").agg(opening=("opening", "sum"), inflow=("inflow", "sum"), outflow=("outflow", "sum"),
                                      closing=("closing", "sum")).sort_index()
        opening = float(per["opening"].iloc[0])
        inflow, outflow = float(per["inflow"].sum()), float(per["outflow"].sum())
        calc = opening + inflow - outflow
        stated = float(per["closing"].iloc[-1])
        rows.append({"brand": br, "source": src, "account": acct, "account_tag": g["account_tag"].iloc[0],
                     "opening": opening, "inflow": inflow, "outflow": outflow, "closing_calc": calc,
                     "closing_stated": stated, "diff": stated - calc, "sheets": ", ".join(g["sheet"].tolist())})
    out = pd.DataFrame(rows)
    return out.sort_values(["brand", "source", "account"]).reset_index(drop=True) if not out.empty else out


def build(cdf: pd.DataFrame, balances: pd.DataFrame, brand: str, periods: list[str]) -> Report:
    tx = select(cdf, brand, periods)
    recs = []
    for g in C.GROUPS:
        sub = tx[tx["group"] == g] if not tx.empty else tx
        if sub is None or sub.empty:
            continue
        recs.append({"group": g, **_cols(sub), "n": len(sub)})
    groups = pd.DataFrame(recs, columns=["group", "bank", "cash", "total", "n"]).set_index("group")
    acc = account_balances(balances, brand, periods)

    def side(col: str, src: str) -> float:
        return float(acc.loc[acc["source"] == src, col].sum()) if not acc.empty else 0.0

    opening = {"bank": side("opening", "bank"), "cash": side("opening", "cash")}
    opening["total"] = opening["bank"] + opening["cash"]
    flows = _cols(tx) if not tx.empty else {"bank": 0.0, "cash": 0.0, "total": 0.0}
    closing_calc = {k: opening[k] + flows[k] for k in ("bank", "cash", "total")}
    stated = {"bank": side("closing_stated", "bank"), "cash": side("closing_stated", "cash")}
    stated["total"] = stated["bank"] + stated["cash"]
    blocks = {}
    for key, _, _ in C.BLOCKS:
        keys = [g for g in groups.index if C.GROUPS[g]["block"] == key]
        blocks[key] = {c: float(groups.loc[keys, c].sum()) if keys else 0.0 for c in ("bank", "cash", "total")}
    return Report(brand, periods, tx, groups, acc, opening, closing_calc, stated, blocks)
