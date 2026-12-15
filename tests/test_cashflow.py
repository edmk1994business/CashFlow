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
    ("Փոխառության վերադարձ", "Նանի ՍՊԸ", "bank", 1, "borrowings"),
    ("մուտք դրակարկ", "", "cash", 1, "internal"),           # typo-tolerant
    ("պոմիդոր 3կգ", "", "cash", -1, "cogs"),
    ("ժավել", "", "cash", -1, "supplies"),
    ("փոխառնություն", "", "cash", 1, "borrowings"),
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


def test_standalone_person_name_is_salary():
    import pandas as pd
    df = pd.DataFrame([{"brand": "chinatown", "source": "cash", "vendor": "", "purpose": p, "cls": "", "gt": "",
                        "amount": -10.0, "fingerprint": p} for p in ("Մելինե", "Սուրեն Պետրոսյան", "նվեր հյուրին")])
    assert K.classify(df, K.STARTER_RULES, {})["group"].tolist() == ["salary", "salary", "unclassified"]


def test_rules_survive_reboot_via_github(tmp_path, monkeypatch):
    """Local disk wiped (Streamlit Cloud reboot): rules come back from the GitHub copy."""
    import base64, json
    from cashflow import rules_store as RS
    files = {}

    class R:
        def __init__(self, code, js=None):
            self.status_code, self._js = code, js or {}
        def json(self):
            return self._js
        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(self.status_code)

    def get(url, params=None, headers=None, timeout=None):
        if "/contents/" in url:
            return R(200, files["f"]) if "f" in files else R(404)
        return R(200, {"default_branch": "main", "object": {"sha": "x"}})

    def put(url, headers=None, json=None, timeout=None):
        files["f"] = {"content": json["content"], "sha": "s"}
        return R(200, {"content": {"sha": "s"}})

    monkeypatch.setattr(RS.requests, "get", get)
    monkeypatch.setattr(RS.requests, "put", put)
    monkeypatch.setattr(RS.requests, "post", lambda *a, **k: R(201))
    sec = {"GITHUB_TOKEN": "t", "GITHUB_REPO": "o/r"}
    a = RS.RulesStore(tmp_path / "a" / "learned_rules.json", tmp_path / "a" / "r.db", syncs=[RS.GitHubSync(sec)])
    a.upsert("vendor", "Նոր Մատակարար", "service")
    b = RS.RulesStore(tmp_path / "b" / "learned_rules.json", tmp_path / "b" / "r.db", syncs=[RS.GitHubSync(sec)])
    assert any(r["pattern"] == "Նոր Մատակարար" for r in b.rules) and b.loaded_from == "GitHub"
