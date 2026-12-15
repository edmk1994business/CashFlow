"""Two-layer classification engine.

Layer 1 — the rulebook (rules_store): row overrides, then every active rule ordered by priority.
          It is seeded with the STARTER_RULES below, which you can edit or delete in the app.
Layer 2 — Armenian text understanding: normalisation (և → եվ, quotes, case, legal forms),
          token/prefix matching (so «աշխատավարձի», «աշխատավարձը» match «աշխատավարձ»),
          unit markers (կգ, հատ, «2կգ»), and an employee-name learner: names seen on salary
          rows («Ջուլիա աշխատավարձ», bank payee «Նիգոյան Անուշ») make later rows that carry only
          that name («Ջուլիա») land in salary too.
Anything still unmatched goes to «Չդասակարգված» and appears in the review queue.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

import pandas as pd

from . import config as C
from .textnorm import norm, tokens, vendor_key


def _r(id_, kind, pattern, group, priority, match="contains", direction="any", source="any", brand="any", note=""):
    return {"id": id_, "kind": kind, "pattern": pattern, "group": group, "priority": priority, "match": match,
            "direction": direction, "source": source, "brand": brand, "note": note, "origin": "starter", "active": True}


FOOD_PREFIX = ("ալյուր|բուս յուղ|բուսայուղ|ձեթ|շաքարավազ|շաքար|բազիլիկ|ռուկոլա|բանջարեղեն|տավար|խոզի|խոզ |"
               "ծովամթերք|պանիր|կարագ|լոլիկ|վարունգ|կարտոֆիլ|սխտոր|գազար|կաղամբ|պղպեղ|կանաչի|սամիթ|մաղադանոս|"
               "համեմունք|սունկ|մրգեր|միրգ|լիմոն|կիտրոն|բրինձ|մակարոն|լապշա|սոուս|քացախ|սոյայի|թթվասեր|մածուն|"
               "սերուցք|ձավար|լոբի|եգիպտացորեն|բրոկոլի|սալաթ|խնձոր|նարինջ|բանան|հյութ|գարեջուր|գինի|օղի|կակաո|"
               "շոկոլադ|ընկույզ|չամիչ|ձիթապտուղ|մայոնեզ|կետչուպ|մանանեխ|իմբիր|կոճապղպեղ|ձմերուկ|սեխ|բադրիջան|"
               "դդմիկ|ծաղկակաղամբ|հնդկաձավար|կաթնաշոռ|յոգուրտ|սպանախ|ազնվամորի|ելակ|կծու|քունջութ|ծնեբեկ|ձվաձեղ|"
               "նուդլս|noodle|tofu|տոֆու|ձկնե|սաղմոն|ծովախեցգետին|կալմար|պոմիդոր|կանաչ սոխ|համեմ|բուլղարական|ճակնդեղ|"
               "սմբուկ|խաղող|սոյա|կրծքամիս|տավարի|խոզի|հավի")
FOOD_EXACT = "աղ|միս|մսի|հավ|հավի|ձու|ձվի|ձուկ|ձկան|կաթ|հաց|սոխ|թեյ|կգ|գր|լ|լիտր|հատ|արկղ|կապոց|փունջ|շիշ|լայմ|նուռ"

# Armenian first names commonly seen in the cash book, and surname endings (-յան, -ունց, -ենց).
FIRST_NAMES = {norm(n) for n in (
    "Ջուլիա Գոհար Ռոբերտ Արման Անուշ Սուրեն Հայկ Մելինե Լիանա Աննա Դիանա Վահե Խորեն Ավետիք Դոնարա "
    "Արամ Արմեն Արթուր Գոռ Դավիթ Տիգրան Կարեն Սամվել Նարեկ Լևոն Գևորգ Հովհաննես Էդգար Վարդան Աշոտ Սերգեյ "
    "Մարիամ Լիլիթ Նարինե Աստղիկ Սոնա Զարուհի Լուսինե Գայանե Արմինե Սյուզաննա Մերի Էլեն Ելենա Նունե Սիրանուշ "
    "Ռուզաննա Հասմիկ Քրիստինե Ալինա Անի Մանե Տաթևիկ Արփինե Զարա Ինգա Կարինե Լաուրա Մարինե Նաիրա Օֆելյա"
).split()}
SURNAME_ENDINGS = ("յան", "յանց", "ունց", "ենց", "յանի")

STARTER_VERSION = 3  # bump when STARTER_RULES change: saved starter rules are refreshed on next start

# Canonical internal-transfer phrases for the typo-tolerant (difflib ≥ 0.80) rule.
INTERNAL_FUZZY = ("մուտք բանկ|մուտք բանկից|մուտք բանկային հաշվին|մուտք դրամարկղ|հաշվի համալրում|ինկասացիա|"
                  "փոխանցում հաշիվների միջեվ|փոխանցում իմ հաշիվների միջեվ|կանխիկացում")
FUZZY_THRESHOLD = 0.80


STARTER_RULES: list[dict] = [
    # ---- strongest signals first -------------------------------------------------
    _r("s-pos-gt", "gt", "CEX|MSC", "sales", 90, "exact", "in", "bank", note="POS/քարտային հաշվարկ (ԳՏ)"),
    _r("s-sales-pos-kw", "keyword", "made in china|madeinchina|nani|նանի", "sales", 125, "word", "in", "bank",
       note="POS տերմինալի մուտք"),
    _r("s-sales-aggregators", "keyword", "ու սնունդ|yandex|յանդեքս|գլովո|glovo|buy.am|բայ ամ|menu.am|wolt", "sales", 92,
       direction="in", source="bank", note="Առաքման հարթակների փոխանցումներ"),
    _r("s-cash-sales", "keyword", "կանխիկ առեվտուր|կանխիկ վաճառք|օրվա հասույթ|հասույթ", "sales", 93,
       direction="in", source="cash", note="Կանխիկ վաճառք"),
    _r("s-cogs-whcash", "keyword", "մուտք պահեստի դրամարկղ|պահեստի դրամարկղ բանջարեղեն", "cogs", 95),
    _r("s-int-bank", "keyword", "հաշվի համալրում|փոխանցում իմ հաշիվների միջեվ|իմ հաշիվների միջեվ|սեփական հաշիվների միջեվ",
       "internal", 100, source="bank", note="Դրամարկղ → Բանկ / բանկ ↔ բանկ"),
    _r("s-int-cash", "keyword", "մուտք դրամարկղ|մուտք բանկային հաշվին|մուտք բանկային հաշիվ|մուտք բանկ|"
       "բանկից դրամարկղ|կանխիկացում|ինկասացիա",
       "internal", 100, source="cash", note="Բանկ ↔ Դրամարկղ"),
    _r("s-tax-refund", "keyword", "վերադարձ հարկատուի հաշվին|հարկի վերադարձ|հարկերի վերադարձ", "tax_refund", 110,
       direction="in", note="Հարկերի վերադարձ (դրական մուտք Հարկեր բաժնում)"),
    _r("s-int-fuzzy", "fuzzy", INTERNAL_FUZZY, "internal", 102,
       note="Տառասխալներով տարբերակներ (օր.՝ «մուտք դրակարկ»), համընկնում ≥ 80%"),
    _r("s-borrow", "keyword", "փոխառ|տված փոխառ|վերադարձրած փոխառ", "borrowings", 120, "word",
       note="Փոխառություն / փոխառու / տրամադրում / վերադարձ · մուտք և ելք · բանկ և դրամարկղ"),
    _r("s-borrow-nani", "keyword", "նանի|nani", "borrowings", 121, "word", source="cash", brand=C.BRAND_CHINA,
       note="Չայնաթաունի դրամարկղից՝ Նանիին"),
    _r("s-borrow-china", "keyword", "չայնա|չայնաթաուն|china|chinatown", "borrowings", 121, "word", source="cash",
       brand=C.BRAND_NANI, note="Նանիի դրամարկղից՝ Չայնաթաունին"),
    _r("s-loan-int", "keyword", "տոկոսի մարում|տոկոսների մարում|տոկոսագումար|վարկի տոկոս", "loan_interest", 130),
    _r("s-loan-princ", "keyword", "վարկի մարում|մայր գումարի մարում|վարկի մայր գումար|վարկի տրամադրում|վարկի ստացում",
       "loan_principal", 131),
    _r("s-fee-gt", "gt", "FEE", "bank_fees", 140, "exact", source="bank"),
    _r("s-fee-kw", "keyword", "գանձում գործարքից|գանձում գործ.|գանձում գործ|pos անբավարար|ծառայությունների վճարում",
       "bank_fees", 141),
    _r("s-medical", "keyword", "ապահովագրության ապահովագրավճար|առողջության համընդհանուր ապահովագր|ապահովագրավճար|"
       "բժշկական", "medical", 150),
    _r("s-tax-specific", "keyword", "եկամտային|եկամտահարկ|դրոշմանիշային վճար|պետական եկամուտների կոմիտե", "taxes", 160),
    _r("s-tax-pek", "keyword", "պեկ", "taxes", 161, "exact"),
    _r("s-capex", "vendor", "Կարգին Շինանյութ|ՆՈՐՄԵՏԱԼ|ԿՈՍՏՐԱ|ԷՅ ՋԻ ԳՐՈՒՊ", "capex", 170,
       note="Շինանյութ և խոհանոցային սարքավորումներ"),
    _r("s-service-v", "vendor", "ՏՈՉ-ՄԱՍՏԵՐ", "service", 180, note="ՀԴՄ սպասարկում"),
    _r("s-service-tst", "vendor", "ՏՍՏ", "service", 180, "exact", note="Լիցենզիա iiko"),
    _r("s-service-kw", "keyword", "linked acc. paym|linked acc|փոխկպ. հաշվից վճ|փոխկպ հաշվից վճ|հդմ սպասարկում|"
       "լիցենզիա iiko|iiko", "service", 181),
    _r("s-telecom", "keyword", "յուքոմ|ucom", "telecom", 190),
    _r("s-staff-taxi", "keyword", "անձնակազմի տաքսի|տաքսի անձնակազմ|աշխատակցի տաքսի|ստաֆի տաքսի", "staff_taxi", 200),
    _r("s-staff-meals", "keyword", "անձնակազմի սնունդ|ստաֆի սնունդ|սթաֆի սնունդ|սթաֆ սուրճ|սթաֆի սուրճ|ստաֆի սուրճ|"
       "սուրճ անձնակազմի|անձնակազմի սուրճ", "staff_meals", 210),
    _r("s-transport", "keyword", "տաքսի", "transport", 220, "word", note="տաքսի պահեստից / տաքսի ծախս"),
    _r("s-salary-kw", "keyword", "աշխատավարձ|ավանս|վերջնահաշվարկ|արձակուրդային|քաղ իրավական|քաղ. իրավական|քաղիրավական|"
       "քաղաքացիաիրավական|վարձատրություն|աշխատանքի վարձատր", "salary", 230),
    _r("s-salary-v", "vendor", "Ավետիսյան Խորեն", "salary", 230, note="Քաղ. իրավական ծառայություն"),
    _r("s-rent", "keyword", "վարձակալ|վարձավճար|վարձ", "rent", 235, "word"),
    _r("s-electricity", "keyword", "էլ.էներգիա|էլեկտրաէներգիա|էլեկտրական ցանցեր|electric networks|ենա", "electricity", 236, "word"),
    _r("s-water", "keyword", "վեոլիա|veolia|ջրմուղ|ջրամատակարար", "water", 236, "word"),
    _r("s-gas", "keyword", "գազպրոմ|gazprom|գազի վճար|գազամատակարար", "gas", 236, "word"),
    _r("s-marketing", "keyword", "գովազդ|մարքեթինգ|instagram|facebook|meta platforms|smm|տպագր", "marketing", 237, "word"),
    _r("s-delivery-out", "keyword", "menu.am|glovo|wolt|yandex eats|յանդեքս իթս", "delivery_fees", 238, direction="out"),
    _r("s-repairs", "keyword", "էլեկտրիկ|լիցքավորում|լվացում|նորոգում|մաքրում", "repairs", 240, note="Վերանորոգում և մաքրում"),
    _r("s-cogs-v", "vendor", "Հայկ Օհանջանյան|Կատրան|Բաղրամյան|Թաջերյան Շանթ|Թանջերյան Շանթ|Կոկա-Կոլա|Կոկա Կոլա|"
       "Սամմուս Թրեյդ|Արզնու Տոհմային|ԻՖԷՊ|ԱՍՄԷՔ", "cogs", 250),
    _r("s-supplies-v", "vendor", "Արտ Գլոբալ|Սերժիկ Զազարյան|Սոֆադ", "supplies", 255),
    _r("s-cogs-goods", "keyword", "ապրանքների դիմաց|ապրանքի դիմաց", "cogs", 260),
    _r("s-supplies-kw", "keyword", "սիֆ|տնտեսական|ծրար|լաթ|սպունգ|ձեռնոց|անձեռոցիկ|զուգարանի թուղթ|լվացող|մաքրող|քլոր|"
       "ժավել|փայլաթիթեղ|սննդային թաղանթ|թաղանթ|"
       "օճառ|սապոն|աղբի տոպրակ", "supplies", 270, "word"),
    _r("s-supplies-exact", "keyword", "ավել|ավելներ|ավելը", "supplies", 271, "exact"),
    _r("s-cogs-food", "keyword", FOOD_PREFIX, "cogs", 280, "word", direction="out", note="Սննդամթերք"),
    _r("s-cogs-units", "keyword", FOOD_EXACT, "cogs", 281, "exact", direction="out", note="Չափման միավորներ և կարճ անուններ"),
    _r("s-supplies-weak", "keyword", "տոպրակ|բաժակ|տուփ", "supplies", 285, "word", direction="out",
       note="Միայն եթե սննդամթերք չկա նույն տողում"),
    _r("s-tax-generic", "keyword", "հարկ|տուրք|պետտուրք", "taxes", 290, "word"),
    _r("s-pos-kw", "keyword", "pos|պոս|քարտային|pos-տերմինալ|terminal", "sales", 300, "word", "in", "bank"),
    _r("s-tips", "keyword", "թեյավճար", "tips", 305, direction="in"),
]

SALARY_STOP = {"աշխատավարձ", "աշխատավարձը", "աշխատավարձի", "կանխավճար", "վերջնահաշվարկ", "արձակուրդային", "ամսվա",
               "ամիս", "մաս", "մնացորդ", "բոնուս", "պարգեվ", "հատ", "և", "եվ", "ու", "հետ", "համար", "դրամ", "վճար"}
SALARY_STOP |= {m.lower() for m in C.MONTHS_HY}


@dataclass
class CompiledRule:
    rule: dict
    alts: list[str]

    def scope_ok(self, brand: str, direction: str, source: str) -> bool:
        r = self.rule
        return ((r["brand"] in ("any", brand)) and (r["direction"] in ("any", direction))
                and (r["source"] in ("any", source)))

    def matches(self, vkey: str, text: str, toks: list[str], gt: str) -> bool:
        kind, mode = self.rule["kind"], self.rule["match"]
        if kind == "gt":
            return gt in self.alts
        if kind == "fuzzy":
            return fuzzy_hit(self.alts, text, toks)
        if kind == "vendor":
            target = vkey or ""
            if not target:  # cash rows often have no partner: look in the description instead
                target = " ".join(toks)
            if mode == "exact":
                return target in self.alts
            return any(a and (a in target) for a in self.alts)
        # keyword
        if mode == "exact":
            return any((" " in a and a == text) or a in toks for a in self.alts)
        if mode == "word":
            for a in self.alts:
                if " " in a or "." in a:
                    if re.search(r"(^|\s)" + re.escape(a), text):
                        return True
                elif any(t.startswith(a) for t in toks):
                    return True
            return False
        return any(a in text for a in self.alts)


def fuzzy_hit(alts: list[str], text: str, toks: list[str], threshold: float = FUZZY_THRESHOLD) -> bool:
    """Typo-tolerant phrase match: any run of words with the phrase's word count whose
    difflib ratio against the phrase is ≥ threshold («մուտք դրակարկ» ≈ «մուտք դրամարկղ»)."""
    words = [t for t in toks if not t.isdigit()]
    for a in alts:
        if a in text:
            return True
        n = len(a.split())
        for i in range(0, max(len(words) - n + 1, 0)):
            if SequenceMatcher(None, a, " ".join(words[i:i + n])).ratio() >= threshold:
                return True
    return False


def compile_rules(rules: list[dict]) -> list[CompiledRule]:
    out = []
    for r in rules:
        if not r.get("active", True) or not str(r.get("pattern", "")).strip():
            continue
        raw = [a.strip() for a in str(r["pattern"]).split("|") if a.strip()]
        if r["kind"] == "gt":
            alts = [a.upper() for a in raw]
        elif r["kind"] == "vendor":
            alts = [vendor_key(a) for a in raw]
        else:
            alts = [norm(a) for a in raw]
        out.append(CompiledRule(r, [a for a in alts if a]))
    origin_rank = {"user": 0, "starter": 1}
    out.sort(key=lambda c: (int(c.rule.get("priority", 10)), origin_rank.get(c.rule.get("origin"), 1),
                            -max((len(a) for a in c.alts), default=0)))
    return out


def row_text(vendor: str, purpose: str, cls: str) -> str:
    return norm(" ".join(x for x in (purpose, cls, vendor) if x))


def classify(txns: pd.DataFrame, rules: list[dict], overrides: dict) -> pd.DataFrame:
    """Return txns + group, layer, rule_id, reason, confidence."""
    df = txns.copy()
    if df.empty:
        for c in ("group", "layer", "rule_id", "reason", "confidence"):
            df[c] = pd.Series(dtype=object)
        return df
    compiled = compile_rules(rules)
    groups, layers, rule_ids, reasons, conf = [], [], [], [], []
    for rec in df.itertuples(index=False):
        direction = "in" if rec.amount > 0 else "out"
        ov = overrides.get(rec.fingerprint)
        if ov and C.resolve_group(ov.get("group")) != C.UNCLASSIFIED:
            groups.append(C.resolve_group(ov["group"])); layers.append("override"); rule_ids.append("")
            reasons.append("Ձեռքով ուղղված տող"); conf.append(1.0)
            continue
        vkey = vendor_key(rec.vendor)
        text = row_text(rec.vendor, rec.purpose, rec.cls)
        toks = tokens(text)
        hit = None
        for cr in compiled:
            if cr.scope_ok(rec.brand, direction, rec.source) and cr.matches(vkey, text, toks, rec.gt):
                hit = cr
                break
        if hit:
            r = hit.rule
            groups.append(C.resolve_group(r["group"])); rule_ids.append(r["id"])
            layers.append("user" if r.get("origin") == "user" else "starter")
            kind_txt = {"vendor": "Մատակարար", "keyword": "Բանալի բառ", "gt": "ԳՏ", "fuzzy": "Մոտավոր"}.get(r["kind"], r["kind"])
            reasons.append(f"{kind_txt}՝ «{r['pattern'][:60]}»")
            conf.append(1.0 if r.get("origin") == "user" else (0.95 if r["kind"] != "keyword" else 0.85))
        else:
            groups.append(C.UNCLASSIFIED); layers.append("none"); rule_ids.append(""); reasons.append(""); conf.append(0.0)
    df["group"], df["layer"], df["rule_id"], df["reason"], df["confidence"] = groups, layers, rule_ids, reasons, conf
    _learn_employee_names(df)
    return df


def _name_tokens(text: str) -> list[str]:
    return [t for t in tokens(text) if not t.isdigit() and len(t) >= 3 and t not in SALARY_STOP]


def looks_like_person(words: list[str], known: set[str]) -> bool:
    """1–3 words, each a learned employee name, a common Armenian first name or a surname (-յան/-ունց/-ենց)."""
    return 1 <= len(words) <= 3 and all(w in known or w in FIRST_NAMES or w.endswith(SURNAME_ENDINGS) for w in words)


def _learn_employee_names(df: pd.DataFrame) -> None:
    """Second pass: cash rows that carry only a person's name (no other purpose) → salary."""
    sal = df[df["group"] == "salary"]
    known: set[str] = set()
    for rec in sal.itertuples(index=False):
        if rec.source == "cash":
            known.update(_name_tokens(rec.purpose))
        if rec.vendor:
            known.update(_name_tokens(rec.vendor))
    mask = (df["group"] == C.UNCLASSIFIED) & (df["amount"] < 0) & (df["source"] == "cash")
    for idx in df.index[mask]:
        words = _name_tokens(df.at[idx, "purpose"]) or _name_tokens(df.at[idx, "vendor"])
        if looks_like_person(words, known):
            df.at[idx, "group"] = "salary"
            df.at[idx, "layer"] = "name"
            df.at[idx, "reason"] = f"Ճանաչված աշխատակից՝ «{' '.join(words)}»"
            df.at[idx, "confidence"] = 0.7


# ---------------------------------------------------------------------------
# Review helpers
# ---------------------------------------------------------------------------
def unrecognized_queue(cdf: pd.DataFrame) -> pd.DataFrame:
    """Unclassified rows grouped by (vendor, description)."""
    u = cdf[cdf["group"] == C.UNCLASSIFIED].copy()
    if u.empty:
        return pd.DataFrame(columns=["direction", "vendor", "purpose", "rows", "total", "inflow", "outflow", "sources", "fps", "brand"])
    u["vkey"] = u["vendor"].fillna("").map(vendor_key)
    u["pkey"] = u["purpose"].fillna("").map(norm)
    u["direction"] = u["amount"].map(lambda a: "in" if a > 0 else "out")
    g = u.groupby(["direction", "vkey", "pkey"], dropna=False)
    out = g.agg(direction=("direction", "first"), vendor=("vendor", "first"), purpose=("purpose", "first"), rows=("amount", "size"),
                total=("amount", "sum"), inflow=("inflow", "sum"), outflow=("outflow", "sum"),
                sources=("source", lambda s: ",".join(sorted(set(s)))),
                brand=("brand", lambda s: ",".join(sorted(set(s)))),
                fps=("fingerprint", list)).reset_index(drop=True)
    out["abs"] = out["total"].abs()
    return out.sort_values(["abs", "rows"], ascending=False).drop(columns="abs").reset_index(drop=True)


def suggest_keyword(purpose: str) -> str:
    """A reasonable default keyword: the description without digits/units, max 4 words."""
    words = [t for t in tokens(purpose) if not t.isdigit() and t not in {"կգ", "հատ", "գր", "լ", "դր", "դրամ"}]
    return " ".join(words[:4])
