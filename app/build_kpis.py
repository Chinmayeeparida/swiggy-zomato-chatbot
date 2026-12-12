"""
Step 6A: Fill the KPI form for each company and year, and save it.

For each annual report:
1. Find the key pages: profit and loss, balance sheet, cash flow, auditor's report,
   and the pages with business numbers (users, order value, adjusted EBITDA).
2. Give those pages to Gemini with a strict form to fill (numbers + page numbers).
3. Save everything in data/kpis.json.

Each report shows two years (this year and last year), so the FY25 and FY26
reports together give three years: FY24, FY25 and FY26.
Run once (and again whenever new reports are added):  python -m app.build_kpis
"""

import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel, Field

from app.read_reports import read_reports

load_dotenv()

KPI_FILE = Path("data/kpis.json")
YEARS_WANTED = {"FY24", "FY25", "FY26"}   # the 3 years we compare
# For years older than the two shown in a report's statements, only trust these
# chart numbers (money figures for older years must come from that year's statements)
CHART_FIELDS = {"monthly_users", "order_value", "adjusted_ebitda"}

# "Cash and cash equivalents" alone hides most of a company's money, because companies
# keep spare money in bank deposits and investments. We add these four lines ourselves
# (in Python, not Gemini) so both companies are measured the same way.
CASH_PARTS = ["cash_and_cash_equivalents", "other_bank_balances",
              "current_investments", "non_current_investments"]

# Human check: numbers a person verified by opening the PDF, where Gemini picked the
# wrong figure. These always replace what Gemini found. Each one names its page as proof.
CORRECTIONS = [
    {"company": "Eternal (Zomato)", "year": "FY24", "field": "adjusted_ebitda", "value": 372,
     "page": 15, "report": "FY25", "label": "Consolidated Adjusted EBITDA",
     "why": "Gemini took plain EBITDA (42) from the same chart"},
    {"company": "Eternal (Zomato)", "year": "FY25", "field": "adjusted_ebitda", "value": 1079,
     "page": 5, "report": "FY25", "label": "Consolidated Adjusted EBITDA",
     "why": "Gemini took plain EBITDA (637) instead of Adjusted EBITDA"},
    {"company": "Eternal (Zomato)", "year": "FY26", "field": "monthly_users", "value": 24.3,
     "page": 18, "report": "FY26", "label": "Average monthly transacting customers - Food delivery",
     "why": "Gemini missed it; FY24 and FY25 (18.4, 20.6) come from the same chart"},
]

# Friendly name and unit for each field (shown in the table and, later, on the screen)
FIELD_INFO = {
    "revenue_from_operations": ("Revenue from operations", "₹ Cr"),
    "total_expenses": ("Total expenses", "₹ Cr"),
    "adjusted_ebitda": ("Adjusted EBITDA", "₹ Cr"),
    "profit_or_loss": ("Profit or loss", "₹ Cr"),
    "cash_and_cash_equivalents": ("Cash and cash equivalents", "₹ Cr"),
    "other_bank_balances": ("Other bank balances", "₹ Cr"),
    "current_investments": ("Investments, short term", "₹ Cr"),
    "non_current_investments": ("Investments, long term", "₹ Cr"),
    "total_cash_and_investments": ("TOTAL cash + investments", "₹ Cr"),
    "borrowings": ("Borrowings", "₹ Cr"),
    "cash_from_operations": ("Cash from operations", "₹ Cr"),
    "monthly_users": ("Monthly users", "million"),
    "order_value": ("Order value", "₹ Cr"),
}

# ---------------------------------------------------------------------------
# 1. Finding the key pages
# ---------------------------------------------------------------------------
# A page belongs to a section if it contains at least one word from EACH group.
# Words are written without spaces, because the PDF reader sometimes breaks words
# with stray spaces ("Le ase liabilities"). We remove all spaces before checking.
PAGE_RULES = {
    "profit_and_loss": [["consolidatedstatementofprofitandloss"], ["revenuefromoperations"],
                        ["totalexpenses"], ["totalincome"]],
    "balance_sheet": [["consolidatedbalancesheet"], ["cashandcashequivalents", "borrowings"],
                      ["totalequity", "totalliabilities", "totalassets"]],
    "cash_flow": [["consolidatedstatementofcashflow", "consolidatedcashflowstatement"],
                  ["operatingactivities"]],
    "auditor": [["independentauditor"], ["consolidatedfinancialstatements"], ["trueandfair"]],
    "adjusted_ebitda": [["adjustedebitda"]],
    "business_numbers": [["transacting"], ["gov", "nov", "ordervalue"]],
}
PAGES_PER_SECTION = {"adjusted_ebitda": 4, "business_numbers": 5}   # others: 2
ALSO_NEXT_PAGE = {"profit_and_loss", "balance_sheet", "cash_flow"}  # statements can run onto the next page


def squash(text: str) -> str:
    """Lower-case and remove every space and line break."""
    return "".join(text.lower().split())


def find_key_pages(report_pages) -> list[int]:
    """Return the page numbers worth sending to Gemini for one report."""
    by_number = {p.metadata["page"]: squash(p.page_content) for p in report_pages}
    chosen = set()
    for section, groups in PAGE_RULES.items():
        hits = [n for n, text in sorted(by_number.items())
                if all(any(word in text for word in group) for group in groups)]
        hits = hits[:PAGES_PER_SECTION.get(section, 2)]
        for n in hits:
            chosen.add(n)
            if section in ALSO_NEXT_PAGE and n + 1 in by_number:
                chosen.add(n + 1)
    return sorted(chosen)


# ---------------------------------------------------------------------------
# 2. The form Gemini must fill
# ---------------------------------------------------------------------------
class Metric(BaseModel):
    value: float | None = Field(None, description="The number, or null if it is not in the pages")
    page: int | None = Field(None, description="Page number from the [Page N] label where it was found")
    label: str | None = Field(None, description="The exact name the report uses for this number")


class YearNumbers(BaseModel):
    year: str = Field(description="Financial year, written like FY26")
    revenue_from_operations: Metric = Field(description="Rs crore")
    total_expenses: Metric = Field(description="Rs crore")
    adjusted_ebitda: Metric = Field(description="ADJUSTED EBITDA only (the company's own non-GAAP measure). "
                                                "NOT plain 'EBITDA'. Rs crore, negative if negative")
    profit_or_loss: Metric = Field(description="Profit or loss for the year, Rs crore, NEGATIVE if a loss")
    cash_and_cash_equivalents: Metric = Field(description="Balance sheet line 'Cash and cash equivalents', Rs crore")
    other_bank_balances: Metric = Field(description="Balance sheet line 'Bank balances other than cash and cash "
                                                    "equivalents', Rs crore")
    current_investments: Metric = Field(description="'Investments' under CURRENT assets on the balance sheet, Rs crore")
    non_current_investments: Metric = Field(description="'Investments' under NON-CURRENT assets on the balance "
                                                        "sheet, Rs crore")
    borrowings: Metric = Field(description="Total borrowings (current + non-current), Rs crore; 0 if none")
    cash_from_operations: Metric = Field(description="Net cash from operating activities, Rs crore, negative if used")
    monthly_users: Metric = Field(description="Average monthly transacting users or customers, in millions")
    order_value: Metric = Field(description="Gross or net order value (GOV, B2C GOV or NOV), Rs crore")


class ReportNumbers(BaseModel):
    years: list[YearNumbers] = Field(description="Every year shown in the pages (statements show 2 years, "
                                                 "KPI charts may show more)")
    auditor_opinion: str = Field(description="'Clean' if the auditor's opinion is unmodified, "
                                             "otherwise a one-line summary of the concern")
    auditor_page: int | None = Field(None, description="Page of the auditor's opinion")


FORM_RULES = """You are filling a financial data form from an Indian company's annual report.
Use ONLY the pages given below. Each page starts with a label like [Page 118].

Rules:
1. Use CONSOLIDATED figures (whole group), never standalone.
2. Fill the form for EVERY year shown. Statements show this year and the previous year;
   KPI charts often show 3 or 4 years. Include those earlier years too.
3. Amounts in Rs crore, as plain numbers without commas (23,053 becomes 23053).
4. Losses and negative values must be negative numbers.
5. For every number, give the page number from the [Page N] label where you found it,
   and the exact name the report uses for it.
6. If a number is not in the pages, leave value and page empty. Never guess or calculate.
7. For users, order value and adjusted EBITDA: use the COMPANY-WIDE (consolidated or
   platform) figure, not a single business such as food delivery only. If only one
   business is given, use it and name the business in the label.
8. "Adjusted EBITDA" and "EBITDA" are DIFFERENT numbers. For adjusted_ebitda, only use a
   number the report explicitly calls Adjusted EBITDA.
9. The balance sheet lists "Investments" twice: once under non-current assets and once
   under current assets. Put each in its own field.
"""


def page_text(report_pages, numbers: list[int]) -> str:
    """Join the chosen pages, each with its [Page N] label."""
    by_number = {p.metadata["page"]: p.page_content for p in report_pages}
    return "\n\n".join(f"[Page {n}]\n{by_number[n]}" for n in numbers)


def clean_year(text: str) -> str | None:
    """'FY 2025-26', 'FY26', '2026' -> 'FY26'."""
    digits = re.findall(r"\d{2}", text)
    return f"FY{digits[-1]}" if digits else None


# ---------------------------------------------------------------------------
# 3. Fill the form for every report and save
# ---------------------------------------------------------------------------
def build_kpis(llm=None) -> dict:
    llm = llm or ChatGoogleGenerativeAI(model=os.environ["GEMINI_MODEL"])
    form_filler = llm.with_structured_output(ReportNumbers)

    pages = read_reports()
    reports = sorted({(p.metadata["company"], p.metadata["year"]) for p in pages},
                     key=lambda r: (r[0], r[1]))   # older reports first

    kpis: dict = {}
    for company, report_year in reports:
        report_pages = [p for p in pages
                        if p.metadata["company"] == company and p.metadata["year"] == report_year]
        key_pages = find_key_pages(report_pages)
        print(f"\n{company} {report_year}: reading pages {key_pages}")

        prompt = f"{FORM_RULES}\n\nPages:\n\n{page_text(report_pages, key_pages)}"
        result: ReportNumbers = form_filler.invoke(prompt)

        company_kpis = kpis.setdefault(company, {"years": {}, "auditor": {}})
        for year_numbers in result.years:
            year = clean_year(year_numbers.year)
            if year not in YEARS_WANTED:
                continue
            # The statements show this year and last year, e.g. FY26 and FY25
            statement_years = {report_year, f"FY{int(report_year[2:]) - 1}"}
            stored = company_kpis["years"].setdefault(year, {})
            for field, metric in year_numbers:
                if field == "year" or metric.value is None:
                    continue
                if year not in statement_years and field not in CHART_FIELDS:
                    continue
                # Newer reports are processed later, so they replace older figures
                stored[field] = {"value": metric.value, "unit": FIELD_INFO[field][1],
                                 "page": metric.page, "label": metric.label, "report": report_year}

        company_kpis["auditor"][report_year] = {"opinion": result.auditor_opinion,
                                                "page": result.auditor_page}

    apply_corrections(kpis)
    add_total_cash(kpis)
    KPI_FILE.write_text(json.dumps(kpis, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved {KPI_FILE}")
    return kpis


def apply_corrections(kpis: dict) -> None:
    """Put the human-checked numbers in place of Gemini's."""
    for fix in CORRECTIONS:
        years = kpis.setdefault(fix["company"], {"years": {}, "auditor": {}})["years"]
        years.setdefault(fix["year"], {})[fix["field"]] = {
            "value": fix["value"], "unit": FIELD_INFO[fix["field"]][1], "page": fix["page"],
            "label": fix["label"], "report": fix["report"], "checked_by": "human"}
    print(f"Applied {len(CORRECTIONS)} human-checked corrections")


def add_total_cash(kpis: dict) -> None:
    """Add cash + bank balances + investments into one total, when all four are found."""
    for data in kpis.values():
        for stored in data["years"].values():
            if all(part in stored for part in CASH_PARTS):
                stored["total_cash_and_investments"] = {
                    "value": sum(stored[part]["value"] for part in CASH_PARTS),
                    "unit": "₹ Cr",
                    "page": stored["cash_and_cash_equivalents"]["page"],
                    "label": "Cash + bank balances + investments (added up by us)",
                    "report": stored["cash_and_cash_equivalents"]["report"],
                }


def print_table(kpis: dict) -> None:
    """Show the numbers so a person can check them against the reports."""
    for company, data in kpis.items():
        print(f"\n{'=' * 70}\n{company}")
        years = sorted(data["years"])
        print(" " * 36 + "".join(y.rjust(20) for y in years))
        for field, (name, unit) in FIELD_INFO.items():
            row = f"{name} ({unit})".ljust(36)
            for y in years:
                m = data["years"][y].get(field)
                cell = "{:,.1f} (p.{})".format(m["value"], m["page"]) if m else "-"
                row += cell.rjust(20)
            print(row)
        # Show the report's own name for the business numbers, to check they match across years
        for field in ["monthly_users", "order_value", "adjusted_ebitda"]:
            labels = {y: data["years"][y][field]["label"] for y in years if field in data["years"][y]}
            print(f"  {field} label: " + " | ".join(f"{y}: {lab}" for y, lab in labels.items()))
        for report_year, a in data["auditor"].items():
            print(f"Auditor ({report_year} report): {a['opinion']} (p.{a['page']})")


def fix_only() -> dict:
    """Apply the corrections to the saved kpis.json, without asking Gemini again."""
    kpis = json.loads(KPI_FILE.read_text(encoding="utf-8"))
    apply_corrections(kpis)
    add_total_cash(kpis)
    KPI_FILE.write_text(json.dumps(kpis, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {KPI_FILE}")
    return kpis


if __name__ == "__main__":
    import sys
    # python -m app.build_kpis             -> read the reports with Gemini (uses 4 requests)
    # python -m app.build_kpis --fix-only  -> only apply corrections (uses 0 requests)
    kpis = fix_only() if "--fix-only" in sys.argv else build_kpis()
    print_table(kpis)
