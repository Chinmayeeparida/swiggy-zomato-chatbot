"""
Step 8: The API, the two doors the screen talks to.

  POST /ask       Door 1: ask a question, get an answer with page numbers
  GET  /kpibrief  Door 2: the ready-made CEO summary (numbers, watch-outs, recommendation)
  GET  /price     Extra: live share prices (not used in the recommendation)
  GET  /health    Quick check that the app is running

Run:   uvicorn app.main:app --reload
Then open http://127.0.0.1:8000/docs to try the doors in your browser.
"""

import json
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.ask import NOT_FOUND, ask
from app.price_check import get_prices

DATA = Path("data")
INVEST_WORDS = ["invest", "recommend", "which company", "which one", "should i buy", "better buy",
                "put my money", "better company", "stronger company"]
PRICE_CACHE_SECONDS = 300   # reuse a live price for 5 minutes, so clicks stay fast
tools = {}                  # the library and Gemini, loaded once when the app starts


# ---------------------------------------------------------------------------
# Part A: Load the slow things ONCE when the app starts, not on every question
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    from langchain_google_genai import ChatGoogleGenerativeAI
    from app.build_store import load_store
    tools["store"] = load_store()
    tools["llm"] = ChatGoogleGenerativeAI(model=os.environ["GEMINI_MODEL"])
    yield
    tools.clear()


app = FastAPI(title="Swiggy vs Zomato annual report chatbot", lifespan=lifespan)


def read_json(name: str):
    path = DATA / name
    if not path.exists():
        raise HTTPException(status_code=503, detail=f"{name} is not ready yet. Run the build steps first.")
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Part B: Door 1, POST /ask
# ---------------------------------------------------------------------------
class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500, examples=["What was Swiggy's revenue in FY26?"])


def is_invest_question(text: str) -> bool:
    text = text.lower()
    return any(word in text for word in INVEST_WORDS)


@app.post("/ask")
def ask_door(body: Question):
    # Investing questions get the recommendation card: same answer every time, no Gemini needed
    if is_invest_question(body.question):
        rec = read_json("recommendation.json")
        return {"type": "recommendation", "answer": rec["lean"], "recommendation": rec, "sources": []}

    try:
        result = ask(body.question, tools["store"], tools["llm"])
    except Exception as error:
        if "429" in str(error) or "RESOURCE_EXHAUSTED" in str(error):
            raise HTTPException(status_code=429, detail="The free daily limit for Gemini is used up. Please try again later.")
        raise HTTPException(status_code=500, detail="Something went wrong. Please try that question again.")

    if result["answer"] == NOT_FOUND:
        return {"type": "not_found", "answer": NOT_FOUND, "sources": []}
    sources = [{"company": c, "report": y, "page": p,
                "text": f"{c.split(' (')[0]} Annual Report {y}, page {p}"}
               for c, y, p in result["sources"]]
    return {"type": "answer", "answer": result["answer"], "sources": sources}


# ---------------------------------------------------------------------------
# Part C: Door 2, GET /kpibrief (ready-made, so it opens instantly)
# ---------------------------------------------------------------------------
@app.get("/kpibrief")
def kpibrief_door():
    brief = read_json("kpibrief.json")
    brief["recommendation"] = read_json("recommendation.json")
    return brief


# ---------------------------------------------------------------------------
# Part D: Extras
# ---------------------------------------------------------------------------
price_cache = {"time": 0.0, "data": None}


@app.get("/price")
def price_door():
    if time.time() - price_cache["time"] > PRICE_CACHE_SECONDS or price_cache["data"] is None:
        price_cache["data"], price_cache["time"] = get_prices(), time.time()
    return price_cache["data"]


@app.get("/health")
def health():
    return {"status": "ok"}
