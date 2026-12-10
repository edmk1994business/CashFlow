"""Workbook ingestion: Dropbox download / upload, and the multi-sheet, multi-bank parser.

Every sheet is scanned and identified on its own:
  * Brand        – ChinaTown or Nani, from the sheet name or the statement header.
  * Source type  – Bank statement (Ամսաթիվ | Փաստ. N | ԳՏ | Հաշիվ | Նպատակ | Ելք | Մուտք | Վճարող/Շահառու)
                   or Cash book (Ամսաթիվ | Գործարքի անվանում | Գործընկերոջ անվանում | Գումարի մուտք |
                   Գումարի ելք | Գործարքի դաս | Մնացորդ).
  * Period       – from the sheet name, the statement header, or the dates themselves.
  * Account      – «Հաշիվ N» for bank statements, «Դրամարկղ» for cash.

No column letters are hard-coded: headers are found by their Armenian names.
"""
from __future__ import annotations

import hashlib
import io
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import openpyxl
import pandas as pd
import requests

from . import config as C
from .textnorm import norm, tokens

ERROR_STRINGS = {"#DIV/0!", "#VALUE!", "#REF!", "#N/A", "#NAME?", "#NUM!", "#NULL!"}
TOTAL_WORDS = ("ընդամենը", "շրջանառություն", "total", "итого")
OPENING_WORDS = ("սկզբնական մնացորդ", "մնացորդ սկզբում", "մնացորդը սկզբում", "opening balance", "входящий остаток")
CLOSING_WORDS = ("վերջնական մնացորդ", "մնացորդ վերջում", "մնացորդը վերջում", "closing balance", "исходящий остаток")
ACCOUNT_RE = re.compile(r"(\d[\d\s-]{9,24}\d)")
NUM_IN_TEXT_RE = re.compile(r"-?\d[\d\s ,]*(?:\.\d+)?")

TXN_COLUMNS = ["brand", "period", "sheet", "source", "account", "account_tag", "date", "doc", "gt", "cp_account",
               "vendor", "purpose", "cls", "inflow", "outflow", "amount", "row", "fingerprint"]


# ---------------------------------------------------------------------------
# Scalar helpers
# ---------------------------------------------------------------------------
def normalize_url(url: str) -> str:
    """Force Dropbox links to direct-download mode (dl=1)."""
    if not url:
        return url
    url = url.strip()
    if "dropbox.com" in url:
        if "dl=0" in url:
            url = url.replace("dl=0", "dl=1")
        elif "dl=1" not in url:
            url += ("&" if "?" in url else "?") + "dl=1"
    return url


def to_number(value) -> float:
    """Excel value → float. Errors, blanks and text become 0.0. Handles '1 234 567,89' and '1,234,567.89'."""
    if value is None or isinstance(value, bool):
        return 0.0
    if isinstance(value, (int, float)):
        f = float(value)
        return 0.0 if f != f or f in (float("inf"), float("-inf")) else f
    s = str(value).strip()
    if not s or s.upper() in ERROR_STRINGS or s.startswith("#"):
        return 0.0
    s = s.replace(" ", "").replace(" ", "").replace(" ", "").replace("֏", "").replace("AMD", "")
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    if "," in s and "." in s:
        s = s.replace(",", "")
    elif "," in s:
        tail = s.rsplit(",", 1)[1]
        s = s.replace(",", "") if len(tail) == 3 else s.replace(",", ".")
    try:
        f = float(s)
    except ValueError:
        return 0.0
    return -f if neg else f


def is_number(value) -> bool:
    if isinstance(value, bool) or value is None:
        return False
    if isinstance(value, (int, float)):
        return value == value
    s = str(value).strip().replace(" ", "").replace(" ", "").replace(",", "").replace(".", "", 1)
    s = s.lstrip("-").strip("()")
    return s.isdigit()


_DATE_RE = re.compile(r"(\d{1,4})\s*[.,/\-\s]\s*(\d{1,2})\s*[.,/\-\s]\s*(\d{2,4})")


def parse_date(value) -> date | None:
    """datetime, Excel serials, '01, 08, 2026', '01.08.2026', '2026-08-01', '01/08/26'."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if 30000 < value < 60000:  # Excel serial
            return (datetime(1899, 12, 30) + timedelta(days=float(value))).date()
        return None
    m = _DATE_RE.search(str(value))
    if not m:
        return None
    a, b, c = m.groups()
    try:
        if len(a) == 4:  # yyyy-mm-dd
            return date(int(a), int(b), int(c))
        y = int(c)
        if y < 100:
            y += 2000
        return date(y, int(b), int(a))
    except ValueError:
        return None


def cell_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def period_key(y: int, m: int) -> str:
    return f"{y:04d}-{m:02d}"


def period_label(p: str) -> str:
    y, m = p.split("-")
    return f"{C.MONTHS_HY[int(m) - 1]} {y}"


# ---------------------------------------------------------------------------
# Sheet identification
# ---------------------------------------------------------------------------
def detect_brand(sheet_name: str, header_text: str = "") -> str | None:
    n = norm(sheet_name)
    toks = set(tokens(sheet_name))
    for brand, markers in C.BRAND_MARKERS.items():
        if any(mk in n for mk in markers):
            return brand
    for brand, short in C.BRAND_TOKENS.items():
        if toks & short:
            return brand
    h = norm(header_text)
    hits = {b: sum(h.count(mk) for mk in mks) for b, mks in C.BRAND_MARKERS.items()}
    best = max(hits, key=hits.get)
    return best if hits[best] else None


def detect_period_in_text(text: str) -> tuple[int | None, int | None]:
    """Month and/or year from free text such as 'Ch Bank Օգոստոս 2026', 'N 08.2026', 'Cash 2026-08'."""
    n = norm(text)
    year = None
    ym = re.search(r"(20\d{2})", n)
    if ym:
        year = int(ym.group(1))
    m = re.search(r"\b(\d{1,2})\s*[.\-/_ ]\s*(20\d{2})\b", n) or re.search(r"\b(20\d{2})\s*[.\-/_ ]\s*(\d{1,2})\b", n)
    if m:
        a, b = m.groups()
        mm, yy = (int(a), int(b)) if len(b) == 4 else (int(b), int(a))
        if 1 <= mm <= 12:
            return mm, yy
    for tok in tokens(text):
        for stem, num in C.MONTH_STEMS:
            if tok.startswith(stem):
                return num, year
    m2 = re.search(r"\b(\d{1,2})\s*[.\-/_]\s*(\d{2})\b", n)  # 08.26
    if m2 and 1 <= int(m2.group(1)) <= 12:
        return int(m2.group(1)), 2000 + int(m2.group(2))
    return None, year


def detect_bank_name(text: str) -> str:
    n = norm(text)
    for k, v in C.BANK_NAMES.items():
        if k in n:
            return v
    return ""


BANK_KEYS = ("ամսաթիվ", "նպատակ", "ելք", "մուտք", "շահառու", "վճարող", "գտ", "փաստ", "debit", "credit", "purpose")
CASH_KEYS = ("ամսաթիվ", "գործարքի անվանում", "գործընկեր", "գումարի մուտք", "գումարի ելք", "գործարքի դաս", "մնացորդ")


def _score(row_norm: list[str], keys) -> int:
    joined = " | ".join(row_norm)
    return sum(1 for k in keys if k in joined)


def find_header(rows: list[list], limit: int = 80) -> tuple[int | None, str | None]:
    best = (None, None, 0)
    for r, row in enumerate(rows[:limit]):
        cells = [norm(cell_text(v)) for v in row]
        if sum(1 for c in cells if c) < 3:
            continue
        cs, bs = _score(cells, CASH_KEYS), _score(cells, BANK_KEYS)
        joined = " | ".join(cells)
        cash_core = ("գործարքի անվանում" in joined or "գումարի մուտք" in joined or "գումարի ելք" in joined)
        if cash_core and (cs >= 4 or ("ամսաթիվ" in joined and "մնացորդ" in joined)):
            return r, "cash"
        if bs >= 4 and bs > best[2]:
            best = (r, "bank", bs)
    return best[0], best[1]


def _map_columns(header_cells: list[str], spec: list[tuple[str, callable]]) -> dict[str, int]:
    found: dict[str, int] = {}
    for ci, h in enumerate(header_cells):
        if not h:
            continue
        for fld, test in spec:
            if fld not in found and test(h):
                found[fld] = ci
                break
    return found


BANK_SPEC = [
    ("date", lambda h: "ամսաթիվ" in h or h in ("date", "дата")),
    ("doc", lambda h: "փաստ" in h or h.startswith("doc") or "№" in h),
    ("gt", lambda h: h.replace("/", "").replace(".", "") in ("գտ", "gt") or h.startswith("գտ ")),
    ("purpose", lambda h: "նպատակ" in h or "purpose" in h or "назначение" in h),
    ("payee", lambda h: "շահառու" in h or "վճարող" in h or "beneficiary" in h or "payer" in h),
    ("out", lambda h: h.startswith("ելք") or h.startswith("դեբետ") or h.startswith("debit")),
    ("in", lambda h: h.startswith("մուտք") or h.startswith("կրեդիտ") or h.startswith("credit")),
    ("cp_account", lambda h: h.startswith("հաշիվ") or h in ("account", "счет")),
]
CASH_SPEC = [
    ("date", lambda h: "ամսաթիվ" in h),
    ("name", lambda h: "գործարքի անվանում" in h or "անվանում" in h or "նկարագր" in h),
    ("partner", lambda h: "գործընկեր" in h),
    ("in", lambda h: "մուտք" in h),
    ("out", lambda h: "ելք" in h),
    ("cls", lambda h: "դաս" in h or "կատեգոր" in h),
    ("bal", lambda h: "մնացորդ" in h),
]


def _value_after_label(rows: list[list], r: int, c: int, label: str = "") -> float | None:
    """Amount for a metadata label such as «Սկզբնական մնացորդ 01/08/2026-ով».

    The label cell itself is never parsed (it carries a date, which used to come out as 1 ֏ / 31 ֏):
    the amount is the first numeric cell to the right on the same row (columns B..G and beyond),
    falling back to the cell directly below the label.
    """
    for v in rows[r][c + 1:]:
        if is_number(v):
            return to_number(v)
    for rr in (r + 1,):
        if rr < len(rows) and c < len(rows[rr]) and is_number(rows[rr][c]):
            return to_number(rows[rr][c])
    return None


def _scan_metadata(rows: list[list], skip: set[int]) -> dict:
    meta: dict = {"opening": None, "closing": None, "account": None, "period_text": ""}
    for r, row in enumerate(rows):
        if r in skip:
            continue
        for c, v in enumerate(row):
            t = norm(cell_text(v))
            if not t:
                continue
            for lbl in OPENING_WORDS:
                if lbl in t and meta["opening"] is None:
                    meta["opening"] = _value_after_label(rows, r, c, lbl)
            for lbl in CLOSING_WORDS:
                if lbl in t and "հասանելի" not in t and meta["closing"] is None:
                    meta["closing"] = _value_after_label(rows, r, c, lbl)
            if meta["account"] is None and ("հաշիվ" in t or "account" in t or "հ/հ" in t):
                for cand in [cell_text(v)] + [cell_text(x) for x in row[c + 1:c + 4]]:
                    m = ACCOUNT_RE.search(cand)
                    if m:
                        meta["account"] = re.sub(r"\D", "", m.group(1))
                        break
            if "ժամանակահատված" in t or "period" in t or "ժամանակաշրջան" in t:
                meta["period_text"] += " " + " ".join(cell_text(x) for x in row[c:c + 4])
    return meta


# ---------------------------------------------------------------------------
# Sheet parsers
# ---------------------------------------------------------------------------
def _get(row: list, idx: int | None):
    if idx is None or idx >= len(row):
        return None
    return row[idx]


def _is_total_row(row: list) -> bool:
    for v in row[:8]:
        t = norm(cell_text(v))
        if t and any(w in t for w in TOTAL_WORDS):
            return True
    return False


def parse_bank_sheet(rows: list[list], hdr: int) -> tuple[list[dict], dict]:
    header = [norm(cell_text(v)) for v in rows[hdr]]
    cols = _map_columns(header, BANK_SPEC)
    start = hdr + 1
    if ("in" not in cols or "out" not in cols) and hdr + 1 < len(rows):  # two-row header (Գումար → Ելք | Մուտք)
        sub = [norm(cell_text(v)) for v in rows[hdr + 1]]
        for k, v in _map_columns(sub, BANK_SPEC).items():
            cols.setdefault(k, v)
        start = hdr + 2
    items, last_date = [], None
    for r in range(start, len(rows)):
        row = rows[r]
        if not any(cell_text(v) for v in row):
            continue
        d = parse_date(_get(row, cols.get("date")))
        if d is None and _is_total_row(row):
            continue
        out_v, in_v = to_number(_get(row, cols.get("out"))), to_number(_get(row, cols.get("in")))
        if not out_v and not in_v:
            continue
        if d is not None:
            last_date = d
        items.append({
            "row": r + 1, "date": d or last_date, "doc": cell_text(_get(row, cols.get("doc"))),
            "gt": cell_text(_get(row, cols.get("gt"))).upper(), "cp_account": cell_text(_get(row, cols.get("cp_account"))),
            "vendor": cell_text(_get(row, cols.get("payee"))), "purpose": cell_text(_get(row, cols.get("purpose"))),
            "cls": "", "inflow": abs(in_v), "outflow": abs(out_v),
        })
    meta = _scan_metadata(rows, skip={it["row"] - 1 for it in items})
    return items, meta | {"columns": cols}


def parse_cash_sheet(rows: list[list], hdr: int) -> tuple[list[dict], dict]:
    header = [norm(cell_text(v)) for v in rows[hdr]]
    cols = _map_columns(header, CASH_SPEC)
    if any(k not in cols for k in ("in", "out", "bal")) and hdr + 1 < len(rows):
        for k, v in _map_columns([norm(cell_text(v)) for v in rows[hdr + 1]], CASH_SPEC).items():
            cols.setdefault(k, v)  # two-row header (Գումար → մուտք | ելք)
    items, opening, closing, last_date, started = [], None, None, None, False
    for r in range(hdr + 1, len(rows)):
        row = rows[r]
        if not any(cell_text(v) for v in row):
            continue
        raw_date = _get(row, cols.get("date"))
        d = parse_date(raw_date)
        name = cell_text(_get(row, cols.get("name")))
        in_v, out_v = to_number(_get(row, cols.get("in"))), to_number(_get(row, cols.get("out")))
        bal_raw = _get(row, cols.get("bal"))
        has_bal = is_number(bal_raw)
        if not in_v and not out_v:
            # Pre-transaction «Մնացորդ» row → opening cash balance.
            if has_bal and not started:
                opening = to_number(bal_raw)  # keeps the one right above the first transaction
            elif has_bal and started:
                closing = to_number(bal_raw)
            if d is not None:
                last_date = d
            continue
        if _is_total_row(row) and d is None:
            if has_bal:
                closing = to_number(bal_raw)
            continue
        if d is not None:
            last_date = d  # forward-fill blank dates
        started = True
        if has_bal:
            closing = to_number(bal_raw)
        items.append({
            "row": r + 1, "date": d or last_date, "doc": "", "gt": "", "cp_account": "",
            "vendor": cell_text(_get(row, cols.get("partner"))), "purpose": name,
            "cls": cell_text(_get(row, cols.get("cls"))), "inflow": abs(in_v), "outflow": abs(out_v),
        })
    if opening is None:
        lbl_meta = _scan_metadata(rows[:hdr], set())
        opening = lbl_meta["opening"]
    if opening is None and items and closing is not None:
        # derive from the first running balance
        first_bal_row = next((it for it in items), None)
        bal0 = to_number(_get(rows[first_bal_row["row"] - 1], cols.get("bal"))) if first_bal_row else None
        if bal0 is not None:
            opening = bal0 - first_bal_row["inflow"] + first_bal_row["outflow"]
    return items, {"opening": opening, "closing": closing, "account": None, "period_text": "", "columns": cols}


# ---------------------------------------------------------------------------
# Workbook
# ---------------------------------------------------------------------------
@dataclass
class CashFlowData:
    txns: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=TXN_COLUMNS))
    balances: pd.DataFrame = field(default_factory=pd.DataFrame)
    sheets: list[dict] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    loaded_at: str = ""

    def periods(self, brand: str) -> list[str]:
        if self.balances.empty:
            return []
        b = self.balances if brand == C.BRAND_ALL else self.balances[self.balances["brand"] == brand]
        return sorted(b["period"].unique().tolist())

    def brands(self) -> list[str]:
        if self.balances.empty:
            return []
        return [b for b in (C.BRAND_CHINA, C.BRAND_NANI) if b in set(self.balances["brand"])]


def _fingerprint(parts: list, seen: Counter) -> str:
    base = "|".join(str(p) for p in parts)
    seen[base] += 1
    return hashlib.sha1(f"{base}|{seen[base]}".encode("utf-8")).hexdigest()[:16]


def parse_workbook(content: bytes, source: str = "") -> CashFlowData:
    data = CashFlowData(sources=[source] if source else [])
    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    except Exception as exc:  # corrupt / not xlsx
        data.issues.append(f"Ֆայլը չհաջողվեց բացել ({exc}).")
        return data
    all_items, bal_rows, seen = [], [], Counter()
    # Pass 1: find header, sheet type and brand for every sheet.
    prepared = []
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        info = {"sheet": ws.title, "status": "skipped", "reason": "", "brand": None, "source": None,
                "period": None, "account": None, "rows": 0}
        data.sheets.append(info)
        if not rows:
            info["reason"] = "դատարկ թերթ"
            continue
        hdr, kind = find_header(rows)
        if kind is None and ("դրամարկղ" in norm(ws.title) or "cash" in norm(ws.title)):
            hdr, kind = find_header(rows, limit=len(rows))
        if kind is None:
            info["reason"] = "վերնագրերի տողը չի գտնվել"
            continue
        head_text = " ".join(cell_text(v) for row in rows[:hdr] for v in row)
        prepared.append({"title": ws.title, "rows": rows, "hdr": hdr, "kind": kind, "info": info,
                         "head_text": head_text, "brand": detect_brand(ws.title, head_text), "inferred": False})
    # A cash sheet often has no company name in it («Դրամարկղ»): take the brand of the nearest
    # recognised sheet before it (else after it), i.e. the restaurant whose bank sheets surround it.
    for i, p in enumerate(prepared):
        if p["brand"] is None:
            near = [q["brand"] for q in reversed(prepared[:i]) if q["brand"] and not q["inferred"]]
            near += [q["brand"] for q in prepared[i + 1:] if q["brand"] and not q["inferred"]]
            if near:
                p["brand"], p["inferred"] = near[0], True
                data.issues.append(f"«{p['title']}» — բրենդը որոշվել է հարևան թերթից՝ {C.BRANDS[near[0]]['label']} "
                                   f"(ավելացրեք «Ch» կամ «N» թերթի անվանմանը՝ ճշգրտության համար)։")
    # Pass 2: parse.
    for p in prepared:
        title, rows, hdr, kind, info, head_text, brand = (p["title"], p["rows"], p["hdr"], p["kind"], p["info"],
                                                          p["head_text"], p["brand"])
        if brand is None:
            info["reason"] = "բրենդը չի ճանաչվել (անվանեք թերթը՝ Ch … / N …)"
            data.issues.append(f"«{title}» — բրենդը չի ճանաչվել, թերթը բաց է թողնվել։")
            continue
        items, meta = parse_bank_sheet(rows, hdr) if kind == "bank" else parse_cash_sheet(rows, hdr)
        # Period: sheet name → statement header → dominant transaction month
        mm, yy = detect_period_in_text(title)
        if mm is None and meta.get("period_text"):
            d0 = parse_date(meta["period_text"])
            if d0:
                mm, yy = d0.month, d0.year
        dates = [it["date"] for it in items if it["date"]]
        if dates:
            (dy, dm), _ = Counter((d.year, d.month) for d in dates).most_common(1)[0]
            if mm is None:
                mm, yy = dm, dy
            elif yy is None:
                yy = dy if dm == mm else Counter(d.year for d in dates).most_common(1)[0][0]
        if mm is None or yy is None:
            info["reason"] = "ամիսը չի որոշվել"
            data.issues.append(f"«{title}» — ամիսը/տարին չի որոշվել, թերթը բաց է թողնվել։")
            continue
        period = period_key(yy, mm)
        if kind == "bank":
            acct = meta.get("account") or re.sub(r"\D", "", title)[-16:] or title
            bank_name = detect_bank_name(head_text)
            tag = f"{bank_name + ' ' if bank_name else ''}…{acct[-4:]}" if acct.isdigit() else acct
        else:
            acct, tag = "Դրամարկղ", "Դրամարկղ"
        opening = meta.get("opening")
        sum_in = sum(i["inflow"] for i in items)
        sum_out = sum(i["outflow"] for i in items)
        if opening is None:
            data.issues.append(f"«{title}» — սկզբնական մնացորդը չի գտնվել, ընդունվել է 0։")
            opening = 0.0
        closing_stated = meta.get("closing")
        computed = opening + sum_in - sum_out
        bal_rows.append({
            "brand": brand, "period": period, "sheet": title, "source": kind, "account": acct,
            "account_tag": tag, "opening": opening, "inflow": sum_in, "outflow": sum_out,
            "closing_computed": computed, "closing_stated": closing_stated,
            "closing": closing_stated if closing_stated is not None else computed,
        })
        for it in items:
            amt = it["inflow"] - it["outflow"]
            fp = _fingerprint([brand, kind, acct, it["date"], round(amt, 2), norm(it["vendor"]), norm(it["purpose"]),
                               it["doc"]], seen)
            all_items.append(it | {"brand": brand, "period": period, "sheet": title, "source": kind,
                                   "account": acct, "account_tag": tag, "amount": amt, "fingerprint": fp})
        info.update(status="ok", brand=brand, source=kind, period=period, account=tag, rows=len(items))
    data.txns = pd.DataFrame(all_items, columns=TXN_COLUMNS) if all_items else pd.DataFrame(columns=TXN_COLUMNS)
    if not data.txns.empty:
        data.txns["date"] = pd.to_datetime(data.txns["date"], errors="coerce")
    data.balances = pd.DataFrame(bal_rows)
    if not data.balances.empty:
        dup = data.balances.groupby(["brand", "period", "account"]).size()
        for (b, p, a), n in dup[dup > 1].items():
            data.issues.append(f"{C.BRANDS[b]['label']} · {period_label(p)} · {a} — {n} թերթ նույն հաշվի համար "
                               f"(գումարվել են միասին, ստուգեք կրկնությունը)։")
    data.loaded_at = datetime.now().strftime("%d.%m.%Y %H:%M")
    return data


# ---------------------------------------------------------------------------
# Download / fallback
# ---------------------------------------------------------------------------
def download(url: str, timeout: int = 30) -> bytes:
    resp = requests.get(normalize_url(url), timeout=timeout, headers={"User-Agent": "cashflow-app/1.0"})
    resp.raise_for_status()
    if resp.content[:2] != b"PK":
        raise ValueError("Ստացված ֆայլը .xlsx չէ (ստուգեք Dropbox հղման dl=1 պարամետրը)")
    return resp.content


def load(url: str, upload: bytes | None = None, upload_name: str = "") -> CashFlowData:
    """Upload wins; otherwise Dropbox; otherwise the newest local copy in data/."""
    if upload:
        return parse_workbook(upload, f"Վերբեռնված ֆայլ · {upload_name}")
    err = ""
    if url:
        try:
            content = download(url)
            try:
                C.DATA_DIR.mkdir(parents=True, exist_ok=True)
                C.LOCAL_FALLBACKS[0].write_bytes(content)
            except OSError:
                pass
            return parse_workbook(content, "Dropbox · Cash-Flow-Ch-N.xlsx")
        except Exception as exc:
            err = str(exc)
    for path in C.LOCAL_FALLBACKS:
        if path.exists():
            data = parse_workbook(path.read_bytes(), f"Տեղային պատճեն · {path.name}")
            if err:
                data.issues.insert(0, f"Dropbox-ը հասանելի չէ ({err[:120]}), օգտագործվել է տեղային պատճենը։")
            return data
    data = CashFlowData()
    data.issues.append(f"Dropbox-ը հասանելի չէ{f' ({err[:160]})' if err else ''} և տեղային պատճեն չկա։")
    return data
