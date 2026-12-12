"""
Step 6C: Build the KPI brief, the CEO summary cards.

Turns the checked numbers (data/kpis.json) and the trap cards (data/watchouts.json)
into plain sentences with arrows, strengths and risks for each company.
Saved in data/kpibrief.json. This is what GET /kpibrief will send to the screen.

No Gemini here: every sentence is built by Python from checked numbers,
so the brief is exact, free and opens instantly.

Run:  python -m app.build_brief
"""

import json
from pathlib import Path

from app.build_watchouts import (NOW, BEFORE, get, growth, load_kpis, money, pct, clean_label,
                                  revenue_jump, borrowed_shine)

WATCHOUT_FILE = Path("data/watchouts.json")
BRIEF_FILE = Path("data/kpibrief.json")
YEARS = ["FY24", "FY25", "FY26"]


# ---------------------------------------------------------------------------
# Part A: One number -> one card line (value, change, arrow, plain sentence, source)
# ---------------------------------------------------------------------------
def source_text(kpis, company, field, year=NOW):
    entry = kpis[company]["years"][year][field]
    name = company.split(" (")[0]          # "Eternal (Zomato)" -> "Eternal"
    return f"{name} Annual Report {entry['report']}, page {entry['page']}"


def trend(kpis, company, field):
    """The 3-year values, for a small chart on the screen."""
    return {y: get(kpis, company, field, y) for y in YEARS if get(kpis, company, field, y) is not None}


def line(name, value_text, change, mood, sentence, kpis, company, field):
    """mood: 'good' (green), 'bad' (red) or 'neutral' (grey) for the screen's colours."""
    return {"name": name, "value": value_text, "change": change,
            "arrow": "↑" if change.startswith("+") else "↓" if change.startswith("-") else "",
            "mood": mood, "sentence": sentence,
            "source": source_text(kpis, company, field), "trend": trend(kpis, company, field)}


def key_numbers(kpis, c) -> list[dict]:
    cards = []

    rev_b, rev_n = get(kpis, c, "revenue_from_operations", BEFORE), get(kpis, c, "revenue_from_operations", NOW)
    g = growth(rev_b, rev_n)
    if revenue_jump(kpis, c):   # the trap: revenue grew much faster than orders
        orders_g = growth(get(kpis, c, "order_value", BEFORE), get(kpis, c, "order_value", NOW))
        cards.append(line("Revenue", money(rev_n), pct(g), "neutral",
                          f"Mostly a change in how sales are counted. Orders grew {orders_g:.0f}%",
                          kpis, c, "revenue_from_operations"))
    else:
        cards.append(line("Revenue", money(rev_n), pct(g), "good" if g > 0 else "bad",
                          f"Sales {'grew' if g > 0 else 'fell'} {abs(g):.0f}% in a year",
                          kpis, c, "revenue_from_operations"))

    pl_b, pl_n = get(kpis, c, "profit_or_loss", BEFORE), get(kpis, c, "profit_or_loss", NOW)
    if pl_n >= 0:
        better = pl_n >= pl_b
        sentence = f"Makes a profit, but it {'rose' if better else 'fell'} from {money(pl_b)}"
        cards.append(line("Profit", money(pl_n), pct(growth(pl_b, pl_n)), "good" if better else "bad",
                          sentence, kpis, c, "profit_or_loss"))
    else:
        bigger = pl_n < pl_b
        sentence = f"Still losing money. The loss got {'bigger' if bigger else 'smaller'} (was {money(abs(pl_b))})"
        change = pct(growth(abs(pl_b), abs(pl_n)))   # +33% means the loss grew 33%
        cards.append(line("Loss", money(abs(pl_n)), change, "bad" if bigger else "good",
                          sentence, kpis, c, "profit_or_loss"))

    cash_b, cash_n = get(kpis, c, "total_cash_and_investments", BEFORE), get(kpis, c, "total_cash_and_investments", NOW)
    ops = get(kpis, c, "cash_from_operations", NOW)
    g = growth(cash_b, cash_n)
    if ops >= 0:
        sentence = f"The business itself brought in {money(ops)} of cash this year"
    else:
        sentence = f"The business itself used {money(abs(ops))} of cash this year"
    mood = "bad" if ops < 0 else "good" if g >= 0 else "neutral"
    cards.append(line("Cash and investments", money(cash_n), pct(g), mood,
                      sentence, kpis, c, "total_cash_and_investments"))

    debt = get(kpis, c, "borrowings", NOW)
    if debt is None or debt == 0:
        cards.append({"name": "Loans", "value": "None", "change": "", "arrow": "", "mood": "good",
                      "sentence": "No borrowings shown in the balance sheet",
                      "source": source_text(kpis, c, "total_cash_and_investments"), "trend": {}})
    else:
        share = debt / cash_n * 100
        cards.append(line("Loans", money(debt), "", "good" if share < 10 else "bad",
                          f"Small: about {share:.0f}% of its cash and investments" if share < 10
                          else f"About {share:.0f}% of its cash and investments",
                          kpis, c, "borrowings"))
    return cards


# ---------------------------------------------------------------------------
# Part B: Business activity (users, order value), each with the company's own label
# ---------------------------------------------------------------------------
def business_numbers(kpis, c) -> list[dict]:
    cards = []
    for field, name, unit in [("order_value", "Order value", " Cr"), ("monthly_users", "Monthly users", " million")]:
        b, n = get(kpis, c, field, BEFORE), get(kpis, c, field, NOW)
        if None in (b, n):
            continue
        value = money(n) if field == "order_value" else f"{n:g}{unit}"
        g = growth(b, n)
        label = clean_label(kpis[c]["years"][NOW][field]["label"])
        cards.append(line(name, value, pct(g), "good" if g > 0 else "bad",
                          f"{'Up' if g > 0 else 'Down'} {abs(g):.0f}% in a year. Counted as: {label}",
                          kpis, c, field))
    return cards


# ---------------------------------------------------------------------------
# Part C: Strengths, risks and a one-line headline, from simple rules
# ---------------------------------------------------------------------------
def strengths_and_risks(kpis, c):
    strengths, risks = [], []
    rev_g = growth(get(kpis, c, "revenue_from_operations", BEFORE), get(kpis, c, "revenue_from_operations", NOW))
    pl_b, pl_n = get(kpis, c, "profit_or_loss", BEFORE), get(kpis, c, "profit_or_loss", NOW)
    ops = get(kpis, c, "cash_from_operations", NOW)
    debt = get(kpis, c, "borrowings", NOW) or 0
    cash = get(kpis, c, "total_cash_and_investments", NOW)

    if revenue_jump(kpis, c):   # judge growth by orders, not the inflated revenue
        rev_g = growth(get(kpis, c, "order_value", BEFORE), get(kpis, c, "order_value", NOW))
        if rev_g > 20:
            strengths.append(f"Growing fast: orders up {rev_g:.0f}% in a year")
    elif rev_g > 20:
        strengths.append(f"Growing fast: sales up {rev_g:.0f}% in a year")
    if pl_n > 0:
        strengths.append(f"Makes a profit ({money(pl_n)})")
    else:
        risks.append(f"Still losing money ({money(abs(pl_n))} loss)")
    if pl_n < pl_b:
        risks.append("Profit fell this year" if pl_n > 0 else "The loss got bigger this year")
    if ops > 0:
        strengths.append("The business brings in cash by itself")
    else:
        risks.append(f"Uses more cash than it brings in ({money(abs(ops))} this year)")
    if debt < 0.1 * cash:
        strengths.append("Almost no loans")
    if borrowed_shine(kpis, c):
        risks.append("Its cash pile grew mainly from money raised from investors")
    if all(a["opinion"].lower().startswith("clean") for a in kpis[c]["auditor"].values()):
        strengths.append("Auditor gave a clean report in both years")

    growth_part = "Growing fast" if rev_g > 20 else "Growing slowly" if rev_g > 0 else "Shrinking"
    if pl_n > 0:
        profit_part = "and profitable" + (", but profit fell this year" if pl_n < pl_b else "")
    else:
        profit_part = "but still losing money" + (", and the loss got bigger" if pl_n < pl_b else "")
    return strengths, risks, f"{growth_part} {profit_part}."


# ---------------------------------------------------------------------------
# Part D: Put it together and save
# ---------------------------------------------------------------------------
def build_brief() -> dict:
    kpis = load_kpis()
    watchouts = json.loads(WATCHOUT_FILE.read_text(encoding="utf-8")) if WATCHOUT_FILE.exists() else []
    brief = {"based_on": "Annual reports FY25 and FY26 (3 years: FY24 to FY26)",
             "compares": f"{NOW} with {BEFORE}", "companies": {}, "watch_outs": watchouts}
    for c in kpis:
        strengths, risks, headline = strengths_and_risks(kpis, c)
        brief["companies"][c] = {"headline": headline, "key_numbers": key_numbers(kpis, c),
                                 "business": business_numbers(kpis, c),
                                 "strengths": strengths, "risks": risks}
    BRIEF_FILE.write_text(json.dumps(brief, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {BRIEF_FILE}")
    return brief


def print_brief(brief):
    """A quick look in the terminal (the real cards appear on the screen in Step 9)."""
    for c, data in brief["companies"].items():
        print(f"\n{'=' * 60}\n{c}: {data['headline']}")
        for card in data["key_numbers"] + data["business"]:
            print(f"  {card['name']}: {card['value']} {card['arrow']} {card['change']}  ({card['mood']})")
            print(f"     {card['sentence']}")
            print(f"     Source: {card['source']}")
        print("  Strengths: " + "; ".join(data["strengths"]))
        print("  Risks:     " + "; ".join(data["risks"]))
    print(f"\nWatch-out cards included: {len(brief['watch_outs'])}")


if __name__ == "__main__":
    print_brief(build_brief())
