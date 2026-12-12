"""
Step 6B: Find the "Watch out" traps and save them as cards.

A trap is a number that looks good (or bad) at first glance but tells the wrong story,
like revenue jumping because a company changed how it counts sales.

How it works:
  Part A  Read the cheat sheet (data/kpis.json from Step 6A)
  Part B  Python checks simple rules to see which traps are present
  Part C  For each trap, search the reports for the reason (our library from Step 4)
  Part D  Gemini writes 2 short "why" pointers from those pages
  Part E  Save all cards in data/watchouts.json

Every NUMBER on a card is worked out by Python. Gemini only explains the reason.

Run:
  python -m app.build_watchouts            -> full run (about 6 Gemini requests)
  python -m app.build_watchouts --dry-run  -> only show which traps fire (0 requests)
"""

import json
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel, Field

load_dotenv()

KPI_FILE = Path("data/kpis.json")
WATCHOUT_FILE = Path("data/watchouts.json")
NOW, BEFORE = "FY26", "FY25"   # we compare the latest year with the year before
REPORT_FOR_NOW = "FY26"         # the report that explains the latest year
PIECES_TO_FETCH = 4


# ---------------------------------------------------------------------------
# Part A: Read the cheat sheet, plus small helpers to write numbers nicely
# ---------------------------------------------------------------------------
def load_kpis() -> dict:
    return json.loads(KPI_FILE.read_text(encoding="utf-8"))


def get(kpis, company, field, year):
    """The number for one company, field and year, or None if missing."""
    entry = kpis.get(company, {}).get("years", {}).get(year, {}).get(field)
    return entry["value"] if entry else None


def source(kpis, company, field, year):
    """Where the number came from, e.g. {'report': 'FY26', 'page': 118}."""
    entry = kpis[company]["years"][year][field]
    return {"company": company, "report": entry["report"], "page": entry["page"]}


def growth(before, now):
    """Percentage change from before to now (works for losses too)."""
    return (now - before) / abs(before) * 100


def money(value):
    """-4154 -> '-₹4,154 Cr'"""
    sign = "-" if value < 0 else ""
    return f"{sign}₹{abs(value):,.0f} Cr"


def clean_label(label):
    """Remove stray unit notes like '(INR million)' from a report's label."""
    return re.sub(r"\s*\(INR[^)]*\)", "", label or "").strip()


def pct(value):
    """168.6 -> '+169%'"""
    return f"{value:+.0f}%"


# ---------------------------------------------------------------------------
# Part B: The trap rules. Each rule looks at the numbers and returns a card
#         (or None if the trap is not there).
# ---------------------------------------------------------------------------
def revenue_jump(kpis, company):
    """Revenue grew much faster than orders: usually a change in how sales are counted."""
    rev_b, rev_n = get(kpis, company, "revenue_from_operations", BEFORE), get(kpis, company, "revenue_from_operations", NOW)
    ord_b, ord_n = get(kpis, company, "order_value", BEFORE), get(kpis, company, "order_value", NOW)
    if None in (rev_b, rev_n, ord_b, ord_n):
        return None
    rev_g, ord_g = growth(rev_b, rev_n), growth(ord_b, ord_n)
    if rev_g - ord_g < 30:   # revenue and orders grew at similar speed: no trap
        return None
    return {
        "key": "revenue_jump", "company": company,
        "title": "Revenue jump",
        "facts": [f"Revenue grew {pct(rev_g)}, but orders grew only {pct(ord_g)}"],
        "tip": "Compare orders, not revenue, to judge real growth this year",
        "search": "why did revenue from operations increase sharply, change in business model or how revenue is counted",
        "sources": [source(kpis, company, "revenue_from_operations", NOW), source(kpis, company, "order_value", NOW)],
    }


def borrowed_shine(kpis, company):
    """Cash went up while the business itself used cash: the money came from investors."""
    cash_b, cash_n = get(kpis, company, "total_cash_and_investments", BEFORE), get(kpis, company, "total_cash_and_investments", NOW)
    ops = get(kpis, company, "cash_from_operations", NOW)
    if None in (cash_b, cash_n, ops) or not (cash_n > cash_b and ops < 0):
        return None
    return {
        "key": "borrowed_shine", "company": company,
        "title": "Bigger cash pile",
        "facts": [f"Cash and investments rose {pct(growth(cash_b, cash_n))} ({money(cash_b)} to {money(cash_n)})",
                  f"But the business itself used {money(abs(ops))} of cash in {NOW}"],
        "tip": "More cash here is raised money, not money the business earned",
        "search": "money raised from investors, fund raise, QIP, share issue proceeds",
        "sources": [source(kpis, company, "total_cash_and_investments", NOW), source(kpis, company, "cash_from_operations", NOW)],
    }


def adjusted_gap(kpis, company):
    """The company's own 'adjusted' number looks much nicer than the real profit or loss."""
    adj, real = get(kpis, company, "adjusted_ebitda", NOW), get(kpis, company, "profit_or_loss", NOW)
    if None in (adj, real):
        return None
    gap = abs(adj - real)
    if gap < 200 or gap < 0.25 * abs(real):
        return None
    real_word = "loss" if real < 0 else "profit"
    return {
        "key": "adjusted_gap", "company": company,
        "title": "Nicer-looking number",
        "facts": [f"The company's own 'Adjusted EBITDA' shows a {'loss' if adj < 0 else 'profit'} of "
                  f"{money(abs(adj))}, but the real {real_word} is {money(abs(real))}"],
        "tip": f"Judge the business by the real {real_word}, the one auditors check",
        "search": "Adjusted EBITDA definition, what is added back or excluded",
        "sources": [source(kpis, company, "adjusted_ebitda", NOW), source(kpis, company, "profit_or_loss", NOW)],
    }


def growing_earning_less(kpis, company):
    """Revenue went up, but profit went down (or the loss got bigger)."""
    rev_b, rev_n = get(kpis, company, "revenue_from_operations", BEFORE), get(kpis, company, "revenue_from_operations", NOW)
    pl_b, pl_n = get(kpis, company, "profit_or_loss", BEFORE), get(kpis, company, "profit_or_loss", NOW)
    if None in (rev_b, rev_n, pl_b, pl_n) or not (rev_n > rev_b and pl_n < pl_b):
        return None
    if pl_n < 0:
        fact = f"Revenue grew {pct(growth(rev_b, rev_n))}, but the loss grew from {money(abs(pl_b))} to {money(abs(pl_n))}"
        title = "Growing, but losing more"
    else:
        fact = f"Revenue grew {pct(growth(rev_b, rev_n))}, but profit fell {abs(growth(pl_b, pl_n)):.0f}% ({money(pl_b)} to {money(pl_n)})"
        title = "Growing, but earning less"
    return {
        "key": "growing_earning_less", "company": company, "title": title,
        "facts": [fact],
        "tip": "Bigger sales only help if they turn into profit over time",
        "search": "why did profit decline or loss increase this year, reasons for higher costs",
        "sources": [source(kpis, company, "profit_or_loss", NOW)],
    }


def wallet_money(kpis):
    """'Cash and cash equivalents' alone can show the wrong company as richer."""
    a, b = list(kpis)[:2]
    cash = {c: get(kpis, c, "cash_and_cash_equivalents", NOW) for c in (a, b)}
    total = {c: get(kpis, c, "total_cash_and_investments", NOW) for c in (a, b)}
    if None in (*cash.values(), *total.values()):
        return None
    richer_by_cash = max(cash, key=cash.get)
    richer_by_total = max(total, key=total.get)
    if richer_by_cash == richer_by_total:
        return None
    return {
        "key": "wallet_money", "company": "Both",
        "title": "Who really has more money",
        "facts": [f"Counting only 'cash': {richer_by_cash} {money(cash[richer_by_cash])} vs "
                  f"{richer_by_total} {money(cash[richer_by_total])}",
                  f"Counting cash + deposits + investments: {richer_by_total} {money(total[richer_by_total])} vs "
                  f"{richer_by_cash} {money(total[richer_by_cash])}"],
        "why": ["Companies keep most spare money in bank deposits and investments, not as plain cash",
                f"So {richer_by_total} actually has more money set aside"],
        "tip": "Always compare total cash and investments, not just cash",
        "sources": [source(kpis, c, "total_cash_and_investments", NOW) for c in (a, b)],
    }


def apples_and_oranges(kpis):
    """The two companies measure users and orders differently."""
    a, b = list(kpis)[:2]
    labels = {}
    for c in (a, b):
        entry = kpis[c]["years"].get(NOW, {})
        if "monthly_users" not in entry:
            return None
        labels[c] = clean_label(entry["monthly_users"]["label"])
    if labels[a].lower() == labels[b].lower():
        return None
    return {
        "key": "apples_and_oranges", "company": "Both",
        "title": "Users are counted differently",
        "facts": [f"{c}: {get(kpis, c, 'monthly_users', NOW):g} million ({labels[c]})" for c in (a, b)],
        "why": ["Each company chooses what it counts, so the two numbers are not the same thing",
                "Comparing their sizes directly can mislead"],
        "tip": "Compare how fast each one is growing, not which number is bigger",
        "sources": [source(kpis, c, "monthly_users", NOW) for c in (a, b)],
    }


COMPANY_RULES = [revenue_jump, borrowed_shine, adjusted_gap, growing_earning_less]
BOTH_RULES = [wallet_money, apples_and_oranges]


def find_traps(kpis) -> list[dict]:
    cards = []
    for company in kpis:
        for rule in COMPANY_RULES:
            card = rule(kpis, company)
            if card:
                cards.append(card)
    for rule in BOTH_RULES:
        card = rule(kpis)
        if card:
            cards.append(card)
    return cards


# ---------------------------------------------------------------------------
# Part C and D: Find the reason in the reports, and let Gemini explain it
# ---------------------------------------------------------------------------
class Why(BaseModel):
    pointers: list[str] = Field(description="2 short pointers explaining the reason, each ending with its "
                                            "source like (Eternal FY26, p. 5). Empty list if the extracts "
                                            "do not explain it.")


WHY_RULES = """You explain a warning about a company's numbers to a busy CEO.
The FACTS below are correct. Do not change, repeat or recalculate them.
Using ONLY the report extracts, write at most 2 short pointers that explain WHY this happened.
- Plain everyday words, no jargon. Each pointer under 25 words.
- End each pointer with its source, like (Eternal FY26, p. 5).
- If the extracts do not explain it, return an empty list. Never guess.
"""


def explain(card, store, llm) -> list[str]:
    """Search the reports for the reason, then ask Gemini for 2 short pointers."""
    only_this_report = {"$and": [{"company": card["company"]}, {"year": REPORT_FOR_NOW}]}
    pieces = store.similarity_search(card["search"], k=PIECES_TO_FETCH, filter=only_this_report)
    extracts = "\n\n---\n\n".join(
        f"[Source: {p.metadata['company']} {p.metadata['year']}, p. {p.metadata['page']}]\n{p.page_content}"
        for p in pieces)
    prompt = (f"{WHY_RULES}\nWARNING: {card['title']}\nFACTS:\n- " + "\n- ".join(card["facts"]) +
              f"\n\nReport extracts:\n\n{extracts}")
    return llm.with_structured_output(Why).invoke(prompt).pointers


# ---------------------------------------------------------------------------
# Part E: Run everything and save
# ---------------------------------------------------------------------------
def build_watchouts(dry_run=False) -> list[dict]:
    kpis = load_kpis()
    cards = find_traps(kpis)
    print(f"Found {len(cards)} traps")

    if not dry_run:
        from app.build_store import load_store
        store = load_store()
        llm = ChatGoogleGenerativeAI(model=os.environ["GEMINI_MODEL"])
        for card in cards:
            if "why" in card:          # cards that compare both companies already have their reason
                continue
            try:
                card["why"] = explain(card, store, llm)
                print(f"  Explained: {card['title']}")
            except Exception as error:
                card["why"] = []
                print(f"  Could not explain '{card['title']}' ({type(error).__name__}). Run again later.")

    for card in cards:
        card.pop("search", None)       # only needed while building
    if not dry_run:
        WATCHOUT_FILE.write_text(json.dumps(cards, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Saved {WATCHOUT_FILE}")
    return cards


def print_cards(cards):
    for card in cards:
        print(f"\n⚠️  {card['company']}: {card['title']}")
        for line in card["facts"] + card.get("why", []):
            print(f"   - {line}")
        print(f"   Tip: {card['tip']}")


if __name__ == "__main__":
    print_cards(build_watchouts(dry_run="--dry-run" in sys.argv))
