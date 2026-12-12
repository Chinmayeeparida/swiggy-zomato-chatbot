"""
Step 5: Answer questions using ONLY the annual reports.

How it works:
1. Look at the question: which company? which year?
2. Search the saved report pieces (Chroma), only in that company / year if mentioned.
3. Give Gemini the pieces plus strict rules.
4. Gemini answers with page numbers, or says "I don't have that information".
"""

import os
import re

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

from app.build_store import load_store

load_dotenv()   # reads GOOGLE_API_KEY and GEMINI_MODEL from the .env file

NOT_FOUND = "I don't have that information"
PIECES_TO_FETCH = 6

# Words in a question that point to each company
COMPANY_WORDS = {
    "Swiggy": ["swiggy", "instamart"],
    "Eternal (Zomato)": ["zomato", "eternal", "blinkit", "district", "hyperpure"],
}

RULES = f"""You are a careful financial analyst answering questions about Swiggy and
Eternal (formerly Zomato), using ONLY the annual report extracts given below.

Rules:
1. Use ONLY the extracts. Never use outside knowledge, news or guesses.
2. After every fact or number, add its source in brackets, like (Swiggy FY26, p. 118).
3. If the extracts do not contain the answer, reply with exactly: {NOT_FOUND}
   and nothing else.
4. When both are available, prefer consolidated (whole group) figures over standalone,
   and say which one you used.
5. Write for a busy CEO: the direct answer first in one short sentence,
   then at most 2 or 3 short supporting points. Plain words, no jargon.
6. Keep amounts as the report shows them (for example, Rs 23,053 crore).
7. Do not give buy or sell advice here. Only report what the documents say.
"""


def find_companies(question: str) -> list[str]:
    """Which companies does the question mention? Empty list = not mentioned."""
    text = question.lower()
    return [name for name, words in COMPANY_WORDS.items() if any(w in text for w in words)]


def find_year(question: str) -> str | None:
    """Find a financial year like 'FY26', 'FY 2026' or '2025-26'. Returns 'FY26' or None."""
    text = question.lower()
    match = re.search(r"fy\s*'?(?:20)?(\d{2})\b", text)        # fy26, fy 26, fy2026
    if match:
        return f"FY{match.group(1)}"
    match = re.search(r"20\d{2}\s*[-/]\s*(?:20)?(\d{2})\b", text)  # 2025-26, 2025-2026
    if match:
        return f"FY{match.group(1)}"
    return None


def reports_with_year(year: str) -> list[str]:
    """A year's numbers appear in that year's report AND in the next year's report
    (as last year's comparison). FY24 -> ['FY24', 'FY25']."""
    number = int(year[2:])
    return [f"FY{number}", f"FY{number + 1}"]


def make_filter(company: str | None, year: str | None) -> dict | None:
    """Build the search filter for Chroma."""
    conditions = []
    if company:
        conditions.append({"company": company})
    if year:
        conditions.append({"year": {"$in": reports_with_year(year)}})
    if not conditions:
        return None
    if len(conditions) == 1:
        return conditions[0]
    return {"$and": conditions}


def find_pieces(store, question: str):
    """Search the reports. If both companies are mentioned, search each one separately."""
    companies = find_companies(question)
    year = find_year(question)

    if len(companies) > 1:
        per_company = PIECES_TO_FETCH // 2
        pieces = []
        for company in companies:
            pieces += store.similarity_search(
                question, k=per_company, filter=make_filter(company, year)
            )
        return pieces

    company = companies[0] if companies else None
    return store.similarity_search(question, k=PIECES_TO_FETCH, filter=make_filter(company, year))


def format_pieces(pieces) -> str:
    """Turn the pieces into labelled text for Gemini."""
    blocks = []
    for piece in pieces:
        m = piece.metadata
        blocks.append(f"[Source: {m['company']} {m['year']}, p. {m['page']}]\n{piece.page_content}")
    return "\n\n---\n\n".join(blocks)


def ask(question: str, store=None, llm=None) -> dict:
    """Answer one question. Returns the answer text and the pages it used."""
    store = store or load_store()
    llm = llm or ChatGoogleGenerativeAI(model=os.environ["GEMINI_MODEL"])

    pieces = find_pieces(store, question)
    if not pieces:
        return {"answer": NOT_FOUND, "sources": []}

    prompt = f"{RULES}\n\nReport extracts:\n\n{format_pieces(pieces)}\n\nQuestion: {question}"
    answer = llm.invoke(prompt).text.strip()

    if answer.startswith(NOT_FOUND):
        return {"answer": NOT_FOUND, "sources": []}

    sources = sorted({(p.metadata["company"], p.metadata["year"], p.metadata["page"]) for p in pieces})
    return {"answer": answer, "sources": sources}


if __name__ == "__main__":
    store = load_store()
    llm = ChatGoogleGenerativeAI(model=os.environ["GEMINI_MODEL"])

    test_questions = [
        "What was Swiggy's revenue from operations in FY26?",
        "How did Blinkit perform in FY26?",
        "What is Swiggy's share price today?",   # not in the reports: should say NOT_FOUND
    ]
    for question in test_questions:
        print("\n" + "=" * 70)
        print("Q:", question)
        result = ask(question, store, llm)
        print("\nA:", result["answer"])
        if result["sources"]:
            print("\nPages searched:", ", ".join(f"{c} {y} p.{p}" for c, y, p in result["sources"]))
