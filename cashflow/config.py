"""Static configuration: data source, brand palettes, cash-flow group catalogue.

Everything a non-developer may want to tweak lives here. Group names reuse the
exact Armenian line names of the P&L report (dashboard/config.py in the P&L
app), plus the cash-flow-only lines (CapEx, loans, borrowings, internal moves).
"""
from __future__ import annotations

from pathlib import Path

# ---------------------------------------------------------------------------
# Paths & data source
# ---------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
DATA_DIR = ROOT_DIR / "data"

CASHFLOW_URL = (
    "https://www.dropbox.com/scl/fi/6qd8zhjo9913430l7pj17/Cash-Flow-Ch-N.xlsx"
    "?rlkey=3vajcmmv5mzaqp8hgr0qhdoq6&dl=1"
)
# Used when Dropbox is unreachable (offline dev / outage).
LOCAL_FALLBACKS = [DATA_DIR / "Cash-Flow-Ch-N.xlsx", DATA_DIR / "cashflow.xlsx"]
CACHE_TTL_SECONDS = 600  # 10 minutes

# Rulebook persistence (JSON is the source of truth; SQLite keeps rules + audit log).
RULES_JSON = DATA_DIR / "learned_rules.json"
LEGACY_RULES_JSON = DATA_DIR / "rules_store.json"  # name used by the first version
GITHUB_RULES_PATH = "data/learned_rules.json"     # path inside the GitHub repo (overridable via secrets)
# Branch the rulebook is committed to. A separate branch keeps Streamlit Cloud from redeploying the app
# on every saved rule; set GITHUB_BRANCH = "main" in secrets to keep it next to the code instead.
GITHUB_RULES_BRANCH = "cashflow-rules"
RULES_DB = DATA_DIR / "rules.db"
DROPBOX_RULES_PATH = "/CashFlow/learned_rules.json"  # overridable via secrets

# Expanded group panels show this many rows before the "show all" toggle.
ROWS_PREVIEW = 15

# ---------------------------------------------------------------------------
# Brands & palettes (identical to the P&L dashboard)
# ---------------------------------------------------------------------------
BRAND_CHINA = "chinatown"
BRAND_NANI = "nani"
BRAND_ALL = "all"

BRANDS = {
    BRAND_CHINA: {
        "label": "Չայնաթաուն", "label_en": "ChinaTown", "logo": "chinatown.png",
        "primary": "#D9383A", "primary_dark": "#A9262A", "soft": "#FDECEC", "bg": "#FFF8F6", "accent2": "#F08A5D",
    },
    BRAND_NANI: {
        "label": "Նանի", "label_en": "Nani", "logo": "nani.png",
        "primary": "#E6A100", "primary_dark": "#B87600", "soft": "#FFF4D6", "bg": "#FFFCF5", "accent2": "#D48806",
    },
    BRAND_ALL: {
        "label": "Միասնական", "label_en": "ChinaTown + Nani", "logo": None,
        "primary": "#334155", "primary_dark": "#1E293B", "soft": "#EEF2F7", "bg": "#F8FAFC", "accent2": "#C9A227",
    },
}

# Brand recognition (sheet names and statement headers). Matched on normalized text.
BRAND_MARKERS = {
    BRAND_CHINA: ["մեյդ ին չայնա", "չայնաթաուն", "չայնա թաուն", "made in china", "madeinchina", "chinatown", "china"],
    BRAND_NANI: ["նանի", "nani"],
}
# Short sheet-name tokens ("Ch Bank 08.2026", "N Դրամարկղ")
BRAND_TOKENS = {BRAND_CHINA: {"ch", "չ", "mic"}, BRAND_NANI: {"n", "ն"}}

POSITIVE = "#1E9E5A"
NEGATIVE = "#D92D20"
TEXT = "#0F172A"
MUTED = "#64748B"

# ---------------------------------------------------------------------------
# Calendar
# ---------------------------------------------------------------------------
MONTHS_HY = ["Հունվար", "Փետրվար", "Մարտ", "Ապրիլ", "Մայիս", "Հունիս",
             "Հուլիս", "Օգոստոս", "Սեպտեմբեր", "Հոկտեմբեր", "Նոյեմբեր", "Դեկտեմբեր"]
MONTH_STEMS = [
    ("հունվ", 1), ("փետ", 2), ("մարտ", 3), ("ապր", 4), ("մայ", 5), ("հունիս", 6),
    ("հուլ", 7), ("օգոս", 8), ("սեպտ", 9), ("հոկտ", 10), ("նոյ", 11), ("դեկտ", 12),
    ("jan", 1), ("feb", 2), ("mar", 3), ("apr", 4), ("may", 5), ("jun", 6),
    ("jul", 7), ("aug", 8), ("sep", 9), ("oct", 10), ("nov", 11), ("dec", 12),
]

# Known Armenian banks, for friendly account tags.
BANK_NAMES = {
    "ամերիա": "Ameria", "ameria": "Ameria", "ինեկո": "Ineco", "ineco": "Ineco", "ակբա": "ACBA", "acba": "ACBA",
    "արդշին": "Ardshin", "ardshin": "Ardshin", "էվոկա": "Evoca", "evoca": "Evoca", "կոնվերս": "Converse",
    "converse": "Converse", "յունիբանկ": "Unibank", "unibank": "Unibank", "իդ բանկ": "IDBank", "idbank": "IDBank",
    "ամիո": "AMIO", "amio": "AMIO", "արարատ": "Ararat", "ararat": "Ararat", "ֆասթ": "Fast", "fast bank": "Fast",
    "հայէկոնոմ": "Armeconom", "armeconom": "Armeconom", "արմսվիս": "Armswiss", "vtb": "VTB", "վտբ": "VTB",
}

# ---------------------------------------------------------------------------
# Cash-flow group catalogue
# ---------------------------------------------------------------------------
# block: in  = ՄՈՒՏՔԵՐ (operating inflows)
#        op  = ԳՈՐԾԱՌՆԱԿԱՆ ԵԼՔԵՐ (operating outflows, P&L names)
#        fin = ՆԵՐԴՐՈՒՄՆԵՐ ԵՎ ՖԻՆԱՆՍԱՎՈՐՈՒՄ
#        int = ՆԵՐՔԻՆ ՏԵՂԱՇԱՐԺԵՐ
#        unc = Չդասակարգված
# label: exact P&L line name where one exists; alias: the short name used day to day.
GROUPS: dict[str, dict] = {}


def _g(key, label, block, pl="", alias="", icon="•"):
    GROUPS[key] = {"label": label, "block": block, "pl": pl, "alias": alias, "icon": icon}


# Inflows
_g("sales", "Վաճառքից մուտքեր", "in", "1.1", "Sales · POS · Yandex/Glovo/Buy.am · կանխիկ", "💳")
_g("tips", "Թեյավճարներ", "in", "1.2", "", "🪙")
_g("other_income", "Այլ մուտքեր", "in", "2", "Այլ վաճառքներ եվ եկամուտներ", "➕")
# Operating outflows (P&L sections 3–8, 11)
_g("cogs", "Նյութածախս", "op", "3", "Մատակարարներ / ապրանքներ", "🥬")
_g("rent", "Վարձակալության ծախսեր", "op", "4.1", "", "🏢")
_g("electricity", "Էլ.էներգիա ծախսեր", "op", "4.2", "", "⚡")
_g("water", "Ջրամատակարարման ծախսեր", "op", "4.3", "", "🚰")
_g("gas", "Գազի ծախսեր", "op", "4.4", "", "🔥")
_g("supplies", "Տնտ. ապրանքների ծախսեր", "op", "4.5", "Տնտեսական", "🧴")
_g("waste", "Արտահանության ծախսեր", "op", "4.6", "", "🗑️")
_g("telecom", "Հեռախոսակապի և ինտերնետի ծախսեր", "op", "4.7", "Ինտերնետ կապ", "📶")
_g("laundry", "Լվացքի եվ մաքրության ծախսեր", "op", "4.8", "", "🧺")
_g("uniforms", "Անձնակազմի հագուստի ծախսեր", "op", "4.9", "", "👕")
_g("staff_meals", "Աշխատակազմի սննդի ծախսեր", "op", "4.10", "Անձնակազմի սնունդ", "🍲")
_g("transport", "Տրանսպորտային ծախսեր", "op", "4.11", "Տրանսպորտային", "🚕")
_g("packaging", "Փաթեթավորման պարագաներ և նյութեր", "op", "4.12", "", "📦")
_g("repairs", "Վերանորոգման և բարեկարգման ծախսեր", "op", "4.13", "Վերանորոգում", "🛠️")
_g("licenses", "Լիցենզիայի եվ թույլտվության ծախսեր", "op", "4.14", "", "📜")
_g("service", "Սպասարկման ծախսեր", "op", "4.15", "Սպասարկում", "🧰")
_g("security", "Անվտանգության և պահպանման ծախսեր", "op", "4.16", "", "🛡️")
_g("small_kitchen", "Փոքր խոհանոցային պարագաների գնման ծախս", "op", "4.18", "", "🍳")
_g("delivery_fees", "Առաքման միջնորդավճարների ծախսեր", "op", "4.20", "", "🛵")
_g("other_ops", "Այլ արտադրական եվ ռեստորանային ծախսեր", "op", "4.21", "", "🏭")
_g("salary", "Անձնակազմի աշխատավարձի ծախսեր", "op", "5.1", "Աշխատավարձ", "👥")
_g("bonus", "Պարգևատրման և բոնուսային ծախսեր", "op", "5.2", "", "🎁")
_g("staff_taxi", "Անձնակազմի տաքսի", "op", "5.5", "Այլ անձնակազմի հետ կապված ծախսեր", "🚖")
_g("medical", "Բժշկական / Ապահովագրական ծախսեր", "op", "5.4", "", "🩺")
_g("marketing", "Մարքեթինգային եվ գովազդային ծախսեր", "op", "6", "Մարքեթինգ", "📣")
_g("representation", "Ներկայացուցչական ծախսեր", "op", "7", "", "🥂")
_g("bank_fees", "Բանկային ծախսեր", "op", "8", "", "🏦")
_g("taxes", "Հարկեր եվ տուրքեր", "op", "11", "Հարկեր", "🧾")
_g("tax_refund", "Հարկերի վերադարձ", "in", "11", "Վերադարձ հարկատուի հաշվին", "↩️")
# Investing & financing
_g("capex", "Կապիտալ ծախսեր / CapEx", "fin", "", "Շինանյութ և սարքավորումներ", "🏗️")
_g("loan_principal", "Վարկի մայր գումարի մարում", "fin", "", "Վարկեր և տոկոսներ", "🏛️")
_g("loan_interest", "Վարկի տոկոսի մարում", "fin", "10", "Բանկային տոկոսների ծախսեր", "💹")
_g("borrowings", "Փոխառություններ և վերադարձներ", "int", "", "Ներխմբային փոխառություններ", "🔁")
_g("loan_return_in", "Փոխառության վերադարձ", "int", "", "մեզ վերադարձված փոխառություն (մուտք)", "↩️")
# Internal
_g("internal", "Ներքին տեղաշարժեր", "int", "", "Բանկ ↔ Դրամարկղ · հաշիվների միջև", "⇄")
# Fallback
_g("unclassified", "Չդասակարգված", "unc", "", "սպասում է ստուգման", "❓")

UNCLASSIFIED = "unclassified"

# Inflow rows on the main page: 1 = actual sales (the 100% base for every expense %), 2 = everything else.
SALES_GROUPS = ["sales"]
OTHER_INFLOW_GROUPS = ["other_income", "tax_refund", "tips"]

# Groups renamed in later versions: old keys found in saved rules / row fixes are mapped here.
GROUP_ALIASES = {"pos_sales": "sales", "cash_sales": "sales"}

# Dropdown order for an inflow (Մուտք > 0); outflows get the remaining groups first.
INFLOW_GROUPS = ["sales", "loan_return_in", "tax_refund", "other_income", "internal", "borrowings", "tips",
                 "loan_principal"]


def resolve_group(g) -> str:
    g = GROUP_ALIASES.get(g, g)
    return g if g in GROUPS else UNCLASSIFIED

BLOCKS = [
    ("in", "ՄՈՒՏՔԵՐ", "Վաճառք (100% բազա) և այլ մուտքեր"),
    ("op", "ԳՈՐԾԱՌՆԱԿԱՆ ԵԼՔԵՐ", "մեծից փոքր · % իրական վաճառքից"),
    ("fin", "ԿԱՊԻՏԱԼ ԾԱԽՍԵՐ ԵՎ ՎԱՐԿԵՐ", "CapEx · բանկային վարկի մարում և տոկոսներ"),
    ("int", "🔄 ՆԵՐՔԻՆ ՏԵՂԱՇԱՐԺԵՐ ԵՎ ՓՈԽԱՌՈՒԹՅՈՒՆՆԵՐ", "չեն մտնում վաճառքի և ծախսերի մեջ"),
    ("unc", "ՉԴԱՍԱԿԱՐԳՎԱԾ", "Ստուգեք «Ստուգում և Հաստատում» էջում"),
]

BLOCK_TOTAL_LABEL = {
    "in": "Ընդամենը մուտքեր",
    "op": "Ընդամենը ելքեր",
    "fin": "Ընդամենը CapEx և վարկեր",
    "int": "Ընդամենը ներքին տեղաշարժեր և փոխառություններ",
    "unc": "Ընդամենը չդասակարգված",
}


def group_label(key: str, with_alias: bool = False) -> str:
    g = GROUPS.get(key)
    if not g:
        return key
    if with_alias and g["alias"]:
        return f"{g['label']} ({g['alias']})"
    return g["label"]


def group_option(key: str) -> str:
    """Label for dropdowns: icon + P&L name + short alias."""
    g = GROUPS.get(key, {"icon": "•", "label": key, "alias": "", "pl": ""})
    code = f"{g['pl']}. " if g.get("pl") else ""
    alias = f" · {g['alias']}" if g.get("alias") else ""
    return f"{g['icon']} {code}{g['label']}{alias}"
