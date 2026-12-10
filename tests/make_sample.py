"""Builds tests/sample_cashflow.xlsx: a synthetic workbook that follows the real layout
(two ChinaTown bank accounts, a ChinaTown cash book, Nani bank + cash, plus a July sheet).
All names and amounts are invented test data."""
from __future__ import annotations

import random
from datetime import date
from pathlib import Path

import openpyxl

OUT = Path(__file__).with_name("sample_cashflow.xlsx")
BANK_HDR = ["Ամսաթիվ", "Փաստ. N", "ԳՏ", "Հաշիվ", "Նպատակ", "Ելք", "Մուտք", "Վճարող/Շահառու"]
CASH_HDR = ["Ամսաթիվ", "Գործարքի անվանում", "Գործընկերոջ անվանում", "Գումարի մուտք", "Գումարի ելք", "Գործարքի դաս", "Մնացորդ"]


def bank_sheet(wb, title, owner, bank, acct, opening, rows, month=8):
    """Real layout: labels with dates in column A (rows 1–12), amounts in column D."""
    ws = wb.create_sheet(title)
    tin = sum(r[4] or 0 for r in rows)
    tout = sum(r[3] or 0 for r in rows)
    bal = opening + tin - tout
    ws.append([owner])
    ws.append([bank])
    ws.append(["Հաշիվ N", None, None, acct])
    ws.append(["Ժամանակահատված", f"01/{month:02d}/2026 - 31/{month:02d}/2026"])
    ws.append([])
    ws.append(["Արժույթ", None, None, "AMD"])
    ws.append([f"Սկզբնական մնացորդ 01/{month:02d}/2026-ով", None, None, opening])
    ws.append(["Մուտքեր", None, None, tin])
    ws.append(["Ելքեր", None, None, tout])
    ws.append([f"Վերջնական մնացորդ 31/{month:02d}/2026-ով", None, None, bal])
    ws.append([f"Վերջնական հասանելի մնացորդ 31/{month:02d}/2026-ով", None, None, bal + 5_000])
    ws.append([])
    ws.append(BANK_HDR)
    for i, (d, gt, purpose, out, inn, payee) in enumerate(rows, 1):
        ws.append([date(2026, month, d), f"{1000 + i}", gt, "", purpose, out or None, inn or None, payee])
    ws.append([None, None, None, None, "Ընդամենը", tout, tin, None])
    return bal


def cash_sheet(wb, title, opening, rows):
    """Real layout: header in row 1, «Դրամարկղ» sub-header under D, E, G in row 2, opening in G3."""
    ws = wb.create_sheet(title)
    ws.append(CASH_HDR)
    ws.append([None, None, None, "Դրամարկղ", "Դրամարկղ", None, "Դրամարկղ"])
    ws.append([None, None, None, None, None, None, opening])
    bal = opening
    last = None
    for d, name, partner, inn, out, cls in rows:
        bal += (inn or 0) - (out or 0)
        ds = f"{d:02d}, 08, 2026" if d != last else None  # blank date → forward-fill
        last = d
        ws.append([ds, name, partner, inn or None, out or None, cls, bal])
    ws.append([None, "Ընդամենը", None, None, None, None, bal])
    return bal


def main():
    random.seed(7)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    wb.create_sheet("Notes").append(["Ծանոթագրություններ"])
    ch = "«ՄԵՅԴ ԻՆ ՉԱՅՆԱ» ՍՊԸ"
    # July account 1 (for range tests)
    jul_close = bank_sheet(wb, "Ch Bank1 07.2026", ch, "Ամերիաբանկ ՓԲԸ", "1570012345678900", 4_000_000, [
        (3, "CEX", "MADE IN CHINA POS 0001 հաշվարկ", 0, 2_500_000, "Ամերիաբանկ"),
        (10, "", "Աշխատավարձ հուլիս", 1_500_000, 0, "Նիգոյան Անուշ"),
    ], month=7)
    rows1 = [(d, "CEX", f"MADE IN CHINA POS 0001 {d}.08", 0, random.randint(600, 900) * 1000, "Ամերիաբանկ")
             for d in (1, 4, 8, 12, 16, 20, 24, 28)]
    rows1 += [
        (2, "", "Վճարում ապրանքների դիմաց", 820_000, 0, "«Կատրան» ՍՊԸ"),
        (3, "", "Վճարում ապրանքների դիմաց", 410_500, 0, "«ԿՈԿԱ-ԿՈԼԱ ՀԵԼԼԵՆԻԿ» ՓԲԸ"),
        (5, "", "Աշխատավարձ օգոստոս", 380_000, 0, "Նիգոյան Անուշ"),
        (5, "", "Աշխատավարձ օգոստոս", 290_000, 0, "Մկրտչյան Արամ"),
        (5, "", "Քաղ իրավական ծառ", 150_000, 0, "Ավետիսյան Խորեն"),
        (6, "FEE", "Գանձում գործարքից", 1_200, 0, ""),
        (7, "", "Եկամտային հարկ", 312_000, 0, "ՊԵԿ"),
        (7, "", "Դրոշմանիշային վճարներ", 15_000, 0, "ՊԵԿ"),
        (9, "", "Վերադարձ հարկատուի հաշվին", 0, 95_000, "ՀՀ Ֆինանսների նախարարություն"),
        (10, "", "Վարկի մարում", 500_000, 0, "Ամերիաբանկ"),
        (10, "", "Տոկոսի մարում", 84_000, 0, "Ամերիաբանկ"),
        (11, "", "Փոխառության տրամադրում", 1_000_000, 0, "Նանի ՍՊԸ"),
        (13, "", "ՀԴՄ սպասարկում", 12_000, 0, "ՏՈՉ-ՄԱՍՏԵՐ ՍՊԸ"),
        (13, "", "Լիցենզիա iiko", 45_000, 0, "ՏՍՏ"),
        (14, "", "Ինտերնետ", 18_000, 0, "ՅՈՒՔՈՄ ՍՊԸ"),
        (15, "", "Ապահովագրության ապահովագրավճարներ", 60_000, 0, "Ինգո Արմենիա"),
        (17, "", "Շինանյութ", 640_000, 0, "Կարգին Շինանյութ ՍՊԸ"),
        (18, "", "Հաշվի համալրում", 0, 700_000, "«ՄԵՅԴ ԻՆ ՉԱՅՆԱ» ՍՊԸ"),
        (19, "", "փոխանցում իմ հաշիվների միջև", 300_000, 0, "«ՄԵՅԴ ԻՆ ՉԱՅՆԱ» ՍՊԸ"),
        (21, "", "Ծառայության դիմաց", 77_000, 0, "Նոր Մատակարար ՍՊԸ"),  # unknown → review queue
        (22, "", "Սպասարկում", 33_000, 0, "Գլոբալ Սերվիս ՍՊԸ"),        # unknown → review queue
    ]
    bank_sheet(wb, "Ch Bank1 08.2026", ch, "Ամերիաբանկ ՓԲԸ", "1570012345678900", jul_close, rows1)
    bank_sheet(wb, "Ch Bank2 08.2026", ch, "Ինեկոբանկ ՓԲԸ", "2050098765432100", 1_200_000, [
        (4, "MSC", "POS terminal settlement", 0, 450_000, "Ինեկոբանկ"),
        (6, "", "Փոխանցում պատվերների դիմաց", 0, 185_000, "«Ու Սնունդ» ՍՊԸ"),
        (7, "", "Yandex Eats payout", 0, 96_000, "ՅԱՆԴԵՔՍ.ԻԹՍ"),
        (9, "", "Գումարի փոխանցում", 0, 40_000, "Պետրոսյան Գոռ"),  # unknown inflow → review
        (19, "", "փոխանցում իմ հաշիվների միջև", 0, 300_000, "«ՄԵՅԴ ԻՆ ՉԱՅՆԱ» ՍՊԸ"),
        (20, "", "Վճարում ապրանքների դիմաց", 210_000, 0, "Սամմուս Թրեյդ ՍՊԸ"),
        (25, "", "Ապրանքի դիմաց", 95_000, 0, "Արտ Գլոբալ ՍՊԸ"),
        (26, "", "POS անբավարար մնացորդ", 2_500, 0, ""),
    ])
    food = ["լոլիկ 5կգ", "վարունգ 3 կգ", "ալյուր 25կգ", "բուս յուղ 5լ", "աղ", "շաքարավազ 10 կգ", "բազիլիկ 4 փունջ",
            "ռուկոլա", "հավի կրծքամիս 8կգ", "տավարի միս 6 կգ", "պանիր 2կգ", "ձու 60 հատ", "կաղամբ", "սոխ 10կգ",
            "կարտոֆիլ 20 կգ", "սխտոր", "կանաչի", "կիտրոն 3կգ", "բրինձ 10կգ", "սոյայի սոուս"]
    cash = [(1, "կանխիկ առևտուր", "", 420_000, 0, "")]
    for i, f in enumerate(food):
        cash.append((1 + i // 3, f, "", 0, random.randint(3, 40) * 1000, ""))
    cash += [
        (2, "մուտք պահեստի դրամարկղ բանջարեղենի համար", "", 0, 60_000, ""),
        (3, "Ջուլիա աշխատավարձ", "", 0, 180_000, ""),
        (3, "Գոհար աշխատավարձ", "", 0, 165_000, ""),
        (3, "հնդիկ աշխատավարձ", "", 0, 200_000, ""),
        (9, "Ջուլիա", "", 0, 20_000, ""),  # name-only row → learned salary
        (4, "անձնակազմի սնունդ", "", 0, 14_000, ""),
        (4, "սթաֆ սուրճ", "", 0, 3_500, ""),
        (5, "տաքսի պահեստից", "", 0, 2_500, ""),
        (5, "անձնակազմի տաքսի", "", 0, 3_000, ""),
        (6, "սիֆ, ծրար", "", 0, 7_800, ""),
        (6, "էլեկտրիկ", "", 0, 25_000, ""),
        (7, "մուտք բանկային հաշվին", "", 0, 700_000, ""),
        (8, "մուտք դրամարկղ", "", 250_000, 0, ""),
        (8, "կանխիկ վաճառք", "", 515_000, 0, ""),
        (9, "ելք Nani", "", 0, 100_000, ""),
        (10, "նվեր հյուրին", "", 0, 9_000, ""),  # unknown → review
    ]
    cash_sheet(wb, "Դրամարկղ", 350_000, cash)  # no brand in the name: inferred from the bank sheets around it
    # Nani
    nn = "«ՆԱՆԻ» ՍՊԸ"
    bank_sheet(wb, "N Bank 08.2026", nn, "Ակբա բանկ", "2200011122233300", 900_000, [
        (3, "CEX", "NANI POS 0007", 0, 1_350_000, "Ակբա բանկ"),
        (11, "", "Փոխառություն", 0, 1_000_000, "«ՄԵՅԴ ԻՆ ՉԱՅՆԱ» ՍՊԸ"),
        (12, "", "Վճարում ապրանքների դիմաց", 260_000, 0, "Արզնու Տոհմային ՍՊԸ"),
        (15, "", "Աշխատավարձ", 540_000, 0, "Սարգսյան Լիլիթ"),
        (16, "FEE", "Ծառայությունների վճարում", 3_000, 0, ""),
    ])
    cash_sheet(wb, "N Դրամարկղ 08.2026", 80_000, [
        (2, "կանխիկ վաճառք", "", 210_000, 0, ""),
        (3, "բանջարեղեն", "", 0, 32_000, ""),
        (4, "ավել", "", 0, 2_000, ""),
    ])
    wb.save(OUT)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
