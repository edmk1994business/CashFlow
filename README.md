# Դրամական հոսքեր · ChinaTown & Nani

Self-learning cash-flow app in Streamlit for **Չայնաթաուն (ChinaTown)** and **Նանի (Nani)**, plus a consolidated **Միասնական** view. Same design system as the P&L dashboard (brand palettes, numbered sidebar pill cards, hidden Streamlit chrome, mobile layout). Expense groups use the exact P&L line names, plus the cash-flow lines (CapEx, loan principal / interest, borrowings, internal transfers, medical/insurance).

## Structure

```
app.py                      entry point: sidebar (brand, period, data), navigation, the three pages
cashflow/config.py          Dropbox link, brand palettes, group catalogue (P&L names + cash-flow lines)
cashflow/textnorm.py        Armenian normalisation (և → եվ, quotes, case, legal forms, tokens)
cashflow/parser.py          download / upload / offline fallback; scans every sheet; bank vs cash; brand, month, account
cashflow/classifier.py      starter rules + rule engine + employee-name learner + review queue helpers
cashflow/rules_store.py     rulebook: rules_store.json + SQLite (rules, overrides, approvals, change log) + Dropbox sync
cashflow/report.py          statement engine: group totals per column, multi-bank balances, reconciliation
cashflow/theme.py           CSS and layout helpers shared with the P&L look
cashflow/ui_report.py       Page 1: KPI cards, clickable group accordions, 15-row smart collapse, accounts table
cashflow/ui_review.py       Page 2: unknowns queue, audit table, final approval · Page 3: rulebook manager
cashflow/excel_export.py    formatted .xlsx (statement with collapsible groups, transactions, accounts, unknowns)
assets/                     chinatown.png, nani.png
tests/                      synthetic workbook generator + pytest suite
```

## How sheets are recognised

Every sheet is scanned; nothing depends on column letters or sheet order.

| What | How |
|---|---|
| Brand | sheet name (`Ch …`, `N …`, `Չայնաթաուն`, `Նանի`) or the statement header (`«ՄԵՅԴ ԻՆ ՉԱՅՆԱ» ՍՊԸ`, `Նանի ՍՊԸ`) |
| Bank statement | header row with `Ամսաթիվ · Փաստ. N · ԳՏ · Հաշիվ · Նպատակ · Ելք · Մուտք · Վճարող/Շահառու`; `Հաշիվ N`, `Սկզբնական մնացորդ`, `Վերջնական մնացորդ` read from the metadata |
| Cash book | header row with `Ամսաթիվ · Գործարքի անվանում · Գործընկերոջ անվանում · Գումարի մուտք · Գումարի ելք · Գործարքի դաս · Մնացորդ`; the pre-transaction `Մնացորդ` row is the opening cash balance; blank dates are forward-filled (`01, 08, 2026` style supported) |
| Month | sheet name (`Օգոստոս 2026`, `08.2026`, `2026-08`), else the statement period, else the most common transaction month |

Several bank sheets for the same brand and month are combined: opening balances are summed, transactions merged into the `Բանկ` column (each keeps its account tag), closing balances summed. For a month range each account contributes the opening of its first month and the closing of its last.

`Opening + inflows − outflows ± internal transfers = closing` is checked per column and shown as **✓ 0 ֏** or the difference, per account too.

## Classification and learning

1. **Row fixes** you make in the audit table (always win).
2. **Rulebook** (yours first, priority 10, then the starter rules 90–310). Rule types: vendor, keyword (contains / word-start / exact), `ԳՏ` code; optional brand, direction and source filters; `a|b|c` alternatives.
3. **Employee-name learner**: names seen on salary rows (`Ջուլիա աշխատավարձ`, bank payee `Նիգոյան Անուշ`) make later rows that carry just the name land in salary.
4. Everything else goes to **Չդասակարգված** and to the review queue.

On the review page choose a group, *Remember by Vendor* or *Remember by Keyword*, and **Save & Remember Forever**. Fixing a row in the audit table also writes a rule (by vendor, or by purpose when the vendor already appears in other groups, e.g. a bank that sends both POS money and loan payments).

### Where the rulebook lives

`data/rules_store.json` (source of truth) and `data/rules.db` (SQLite mirror + approvals + change log). **Streamlit Cloud wipes local files on every restart or redeploy**, so for production set the Dropbox secrets (see `.streamlit/secrets.toml.example`): the JSON is then pulled at start-up and pushed after every change. Without them, export a backup `.xlsx` from the Rulebook page from time to time (you can also commit `data/rules_store.json` to the repo as a baseline).

## Deploy to Streamlit Community Cloud

1. Push this folder to a **private** GitHub repository.
2. share.streamlit.io → **New app** → the repo → main file `app.py`.
3. **Settings → Secrets**: paste `.streamlit/secrets.toml.example`, fill in the Dropbox values.

Local run:

```bash
pip install -r requirements.txt
streamlit run app.py          # ?refresh=1 forces a fresh download
python tests/make_sample.py && pytest -q
```
