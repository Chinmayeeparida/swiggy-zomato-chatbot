"""
Try your own questions in the terminal.

Type a question and press Enter. Type 'exit' to stop.
Run with:  python -m app.try_questions
"""

import os

from langchain_google_genai import ChatGoogleGenerativeAI

from app.ask import ask
from app.build_store import load_store

if __name__ == "__main__":
    print("Loading the reports database...")
    store = load_store()
    llm = ChatGoogleGenerativeAI(model=os.environ["GEMINI_MODEL"])
    print("Ready. Ask about Swiggy and Zomato (type 'exit' to stop).")

    while True:
        question = input("\nYour question: ").strip()
        if question.lower() in {"exit", "quit", "q"}:
            print("Bye!")
            break
        if not question:
            continue   # empty line: just ask again

        try:
            result = ask(question, store, llm)
        except Exception as error:
            # Show a calm message instead of a long red error
            if "429" in str(error) or "RESOURCE_EXHAUSTED" in str(error):
                print("\nSorry, the free daily limit for Gemini is used up. Please try again later.")
            else:
                print("\nSorry, something went wrong. Please try that question again.")
            continue
        print("\nAnswer:", result["answer"])
        if result["sources"]:
            pages = ", ".join(f"{c} {y} p.{p}" for c, y, p in result["sources"])
            print("Pages searched:", pages)
