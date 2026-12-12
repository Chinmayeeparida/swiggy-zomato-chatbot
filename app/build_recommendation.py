"""
Step 7A: The recommendation card, based ONLY on the annual reports.

Four simple checks for each company:
  1. Is it growing?        Orders (or sales) up 20% or more in a year
  2. Is it making money?   A profit, and the business brings in cash by itself
  3. Is it safe?           Few loans, and enough cash to keep going
  4. Can we trust it?      The auditor gave a clean report in both years

Then a clear lean, what could change it, and "for information, not financial advice".
No Gemini and no share price here. Saved in data/recommendation.json.

Run:  python -m app.build_recommendation
"""

import json
from pathlib import Path

from app.build_watchouts import NOW, BEFORE, get, growth, load_kpis, money, revenue_jump

RECOMMENDATION_FILE = Path("data/recommendation.json")
SHORT = {"Eternal (Zomato)": "Eternal", "Swiggy": "Swiggy"}


def real_growth(kpis, c):
    """Growth in orders if revenue is inflated by a counting change, otherwise growth in sales."""
    if revenue_jump(kpis, c):
        return growth(get(kpis, c, "order_value", BEFORE), get(kpis, c, "order_value", NOW)), "orders"
    return growth(get(kpis, c, "revenue_from_operations", BEFORE),
                  get(kpis, c, "revenue_from_operations", NOW)), "sales"


# ---------------------------------------------------------------------------
# The 4 checks. Each returns (passed: True/False, plain sentence)
# ---------------------------------------------------------------------------
def check_growing(kpis, c):
    g, what = real_growth(kpis, c)
    return g >= 20, f"{what.capitalize()} up {g:.0f}% in a year"


def check_making_money(kpis, c):
    profit = get(kpis, c, "profit_or_loss", NOW)
    ops = get(kpis, c, "cash_from_operations", NOW)
    if profit > 0 and ops > 0:
        return True, f"Profit of {money(profit)}, and the business brings in cash"
    if profit > 0:
        return False, f"Profit of {money(profit)}, but the business uses more cash than it brings in"
    return False, f"Loss of {money(abs(profit))}, and the business used {money(abs(ops))} of cash"


def check_safe(kpis, c):
    cash = get(kpis, c, "total_cash_and_investments", NOW)
    debt = get(kpis, c, "borrowings", NOW) or 0
    ops = get(kpis, c, "cash_from_operations", NOW)
    loans = "no loans" if debt == 0 else f"loans of only {money(debt)}" if debt < 0.1 * cash else f"loans of {money(debt)}"
    if ops >= 0:
        return debt < 0.5 * cash, f"{money(cash)} in cash and investments, {loans}"
    years_left = cash / abs(ops)   # how long the money lasts if it keeps losing cash at this speed
    return years_left >= 2, (f"{money(cash)} in cash and investments, {loans}. At this year's speed of "
                             f"using cash, it lasts about {years_left:.1f} years")


def check_trust(kpis, c):
    reports = kpis[c]["auditor"]
    clean = all(a["opinion"].lower().startswith("clean") for a in reports.values())
    if clean:
        return True, f"Auditor gave a clean report in {len(reports)} of {len(reports)} years"
    return False, "The auditor raised a concern. Read the auditor's report before trusting the numbers"


CHECKS = [("Is it growing?", check_growing), ("Is it making money?", check_making_money),
          ("Is it safe?", check_safe), ("Can we trust the numbers?", check_trust)]
# What a company would need to do to pass each check (used in "what could change this")
NEEDS = {"Is it growing?": "grow faster", "Is it making money?": "start making a profit",
         "Is it safe?": "build more cash or cut its loans", "Can we trust the numbers?": "get a clean auditor report"}


# ---------------------------------------------------------------------------
# Put the checks together, decide the lean, and save
# ---------------------------------------------------------------------------
def build_recommendation() -> dict:
    kpis = load_kpis()
    companies = list(kpis)
    rows, score = [], {c: 0 for c in companies}
    for question, check in CHECKS:
        row = {"question": question, "results": {}}
        for c in companies:
            passed, sentence = check(kpis, c)
            row["results"][c] = {"passed": passed, "sentence": sentence}
            score[c] += passed
        rows.append(row)

    best, other = sorted(companies, key=lambda c: score[c], reverse=True)
    if score[best] == score[other]:
        lean = "Based only on the annual reports, neither company is clearly stronger."
    else:
        lean = (f"Based only on the annual reports, {SHORT[best]} looks stronger "
                f"({score[best]} of 4 checks vs {score[other]} of 4).")

    # What could change the picture: the checks the leaning company passes and the other fails
    changes = []
    for row in rows:
        if row["results"][best]["passed"] and not row["results"][other]["passed"]:
            changes.append(f"{SHORT[other]} would need to {NEEDS[row['question']]}")
    changes.append(f"{SHORT[best]} would lose ground if its profit keeps falling"
                   if get(kpis, best, "profit_or_loss", NOW) < get(kpis, best, "profit_or_loss", BEFORE)
                   else f"{SHORT[best]} would lose ground if its growth slows sharply")

    result = {"checks": rows, "score": score, "lean": lean, "leaning_to": best if score[best] != score[other] else None,
              "what_could_change": changes,
              "based_on": "Based on 3 years of annual reports (FY24 to FY26). Share price not used.",
              "disclaimer": "For information, not financial advice."}
    RECOMMENDATION_FILE.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {RECOMMENDATION_FILE}")
    return result


def print_recommendation(r):
    for row in r["checks"]:
        print(f"\n{row['question']}")
        for c, res in row["results"].items():
            print(f"  {'✓' if res['passed'] else '✗'} {c}: {res['sentence']}")
    print(f"\n{r['lean']}")
    print("What could change this:")
    for line in r["what_could_change"]:
        print(f"  - {line}")
    print(f"\n{r['based_on']}\n{r['disclaimer']}")


if __name__ == "__main__":
    print_recommendation(build_recommendation())
