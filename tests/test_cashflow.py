"""pytest -q  — parser, classifier and reconciliation against the synthetic workbook."""
from pathlib import Path

import pytest

from cashflow import classifier as K
from cashflow import parser as P
from cashflow import report as R
from cashflow.textnorm import norm

SAMPLE = Path(__file__).with_name("sample_cashflow.xlsx")


@pytest.fixture(scope="module")
def data():
    if not SAMPLE.exists():
        import subprocess, sys
        subprocess.run([sys.executable, str(Path(__file__).with_name("make_sample.py"))], check=True)
    return P.parse_workbook(SAMPLE.read_bytes(), "test")


@pytest.fixture(scope="module")
def cdf(data):
    return K.classify(data.txns, K.STARTER_RULES, {})


def test_sheets_detected(data):
    ok = [s for s in data.sheets if s["status"] == "ok"]
    assert len(ok) == 6
    assert {(s["brand"], s["source"]) for s in ok} == {("chinatown", "bank"), ("chinatown", "cash"),
                                                       ("nani", "bank"), ("nani", "cash")}


def test_multi_bank_opening_is_summed(data, cdf):
    rep = R.build(cdf, data.balances, "chinatown", ["2026-08"])
    assert rep.opening["bank"] == 5_000_000 + 1_200_000
    assert rep.opening["cash"] == 350_000
    assert rep.reconciled


def test_range_uses_first_opening_last_closing(data, cdf):
    rep = R.build(cdf, data.balances, "chinatown", ["2026-07", "2026-08"])
    assert rep.opening["bank"] == 4_000_000 + 1_200_000
    assert rep.reconciled


def test_cash_dates_forward_filled(data):
    cash = data.txns[data.txns["source"] == "cash"]
    assert cash["date"].notna().all()


@pytest.mark.parametrize("purpose,vendor,source,amount,group", [
    ("Ջուլիա աշխատավարձ", "", "cash", -1, "salary"),
    ("կանխիկ առևտուր", "", "cash", 1, "sales"),
    ("Yandex Eats payout", "ՅԱՆԴԵՔՍ", "bank", 1, "sales"),
    ("Փոխառության վերադարձ", "Նանի ՍՊԸ", "bank", 1, "loan_return_in"),
    ("Հաշվի համալրում", "«ՆԱՆԻ» ՍՊԸ", "bank", 1, "internal"),
    ("փոխանցում իմ հաշիվների միջև", "", "bank", -1, "internal"),
    ("Վերադարձ հարկատուի հաշվին", "ՀՀ Ֆինանսների նախարարություն", "bank", 1, "tax_refund"),
    ("Վճարում ապրանքների դիմաց", "«Կատրան» ՍՊԸ", "bank", -1, "cogs"),
    ("անձնակազմի տաքսի", "", "cash", -1, "staff_taxi"),
    ("տաքսի պահեստից", "", "cash", -1, "transport"),
    ("ավելացում", "", "cash", -1, "unclassified"),   # «ավել» must not match by prefix
])
def test_rules(purpose, vendor, source, amount, group):
    import pandas as pd
    df = pd.DataFrame([{"brand": "chinatown", "source": source, "vendor": vendor, "purpose": purpose, "cls": "",
                        "gt": "", "amount": float(amount), "fingerprint": "x"}])
    assert K.classify(df, K.STARTER_RULES, {}).iloc[0]["group"] == group


def test_employee_name_learning(cdf):
    row = cdf[(cdf["purpose"] == "Ջուլիա")].iloc[0]
    assert row["group"] == "salary" and row["layer"] == "name"


def test_norm_ligature():
    assert norm("առևտուր") == norm("առեվտուր")


def test_closing_not_taken_from_date_in_label(data):
    b = data.balances[(data.balances["brand"] == "chinatown") & (data.balances["source"] == "bank")]
    assert (b["closing_stated"] > 100).all()          # never 1 ֏ / 31 ֏
    assert (b["closing_stated"] == b["closing_computed"]).all()  # «հասանելի» line ignored


def test_unbranded_cash_sheet_inferred(data):
    s = next(s for s in data.sheets if s["sheet"] == "Դրամարկղ")
    assert s["status"] == "ok" and s["brand"] == "chinatown" and s["source"] == "cash"


def test_unknown_inflow_in_queue(cdf):
    q = K.unrecognized_queue(cdf)
    assert {"in", "out"} <= set(q["direction"])
