"""
Step 9: The screen the CEO sees (the "dining room").

It never touches the reports or Gemini itself. It only places orders with
the waiter (our API from Step 8) and shows what comes back as simple cards.

Run (with the API already running in another terminal):
    streamlit run app/screen.py
"""

import os

import requests
import streamlit as st

API = os.environ.get("API_URL", "http://127.0.0.1:8000")
COMPANIES = ["Swiggy", "Eternal (Zomato)"]
SUGGESTIONS = ["What was Swiggy's revenue in FY26?",
               "How did Blinkit do in FY26?",
               "Which company should I invest in?"]
VIEWS = ["CEO summary", "Revenue", "Profit or loss", "Cash and debt",
         "Watch out", "Recommendation", "Price check"]

st.set_page_config(page_title="Swiggy vs Zomato", page_icon="📊", layout="wide")

# ---------------------------------------------------------------------------
# Part A: The look (colours and card style). We'll make it more colourful later.
# ---------------------------------------------------------------------------
st.markdown("""
<style>
/* Colours: deep navy, teal, mint green, soft red, pale aqua */
:root {--navy:#0b2545; --navy2:#13315c; --teal:#1d7a8c; --mint:#3fbf8f; --red:#d0645a; --aqua:#eef8f6;}

/* Page background */
[data-testid="stAppViewContainer"] {background: linear-gradient(180deg, #f4fbfa 0%, #e4f3ef 100%);}
[data-testid="stHeader"] {background: transparent;}

/* Sidebar: navy, white text */
[data-testid="stSidebar"] {background: linear-gradient(180deg, var(--navy) 0%, var(--navy2) 60%, #1b4d6b 100%);}
[data-testid="stSidebar"] * {color: #e8f1f8 !important;}
[data-testid="stSidebar"] .stButton button {background: rgba(255,255,255,0.06); border: 1px solid rgba(127,224,176,0.35);
    border-radius: 10px; text-align: left;}
[data-testid="stSidebar"] .stButton button:hover {background: rgba(63,191,143,0.25); border-color: var(--mint);}

/* Title banner: navy to teal to green */
.banner {background: linear-gradient(120deg, var(--navy) 0%, var(--teal) 55%, var(--mint) 100%);
    border-radius: 18px; padding: 28px 20px; margin: 10px 0 22px 0; text-align: center;
    box-shadow: 0 8px 24px rgba(11,37,69,0.18);}
.title {font-size: 2.2rem; font-weight: 800; color: #ffffff;}
.subtitle {color: #d7f5ea; margin-top: 4px;}

/* Suggestion buttons in the middle */
.main .stButton button, [data-testid="stMain"] .stButton button {background: #ffffff; border: 1px solid #b9e3d6;
    color: var(--navy); border-radius: 12px;}
[data-testid="stMain"] .stButton button:hover {border-color: var(--mint); background: #f0fbf6;}

/* Cards with a navy header strip */
.card {border: 1px solid #d3ebe5; border-radius: 14px; padding: 0 18px 14px 18px; margin-bottom: 12px;
    background: #ffffff; box-shadow: 0 4px 14px rgba(11,37,69,0.08); overflow: hidden;}
.card h4 {margin: 0 -18px 12px -18px; padding: 9px 18px; background: var(--navy); color: #ffffff;
    font-size: 0.8rem; letter-spacing: 0.06em; text-transform: uppercase;}
.big {font-size: 1.6rem; font-weight: 800; color: var(--navy);}
.good {color: #17945f; font-weight: 700;}
.bad {color: var(--red); font-weight: 700;}
.neutral {color: #5b7083; font-weight: 700;}
.sentence {color: #26415e; margin-top: 4px;}
.source {color: #8aa0b3; font-size: 0.78rem; margin-top: 8px;}
.warn {border-left: 5px solid #f2b544;}
.warn h4 {background: linear-gradient(90deg, var(--navy), #8a6d1f);}
.lean {padding: 16px 18px; border-left: 6px solid var(--mint); background: linear-gradient(90deg, #e6f7f0, #ffffff);
    font-size: 1.1rem; color: var(--navy); font-weight: 600;}
.company {font-size: 1.2rem; font-weight: 800; color: var(--navy); margin: 8px 0 4px 0;}
.headline {color: var(--teal); font-weight: 600; margin-bottom: 10px;}
h2, h3 {color: var(--navy) !important;}

/* Number cards: all the same height, source line always at the bottom */
.num {min-height: 270px; display: flex; flex-direction: column;}
.num .source {margin-top: auto; padding-top: 8px;}

/* Recommendation pieces */
.verdict {background: linear-gradient(120deg, var(--navy) 0%, var(--teal) 60%, var(--mint) 100%); color: #fff;
    border-radius: 16px; padding: 18px 22px; margin-bottom: 16px; box-shadow: 0 8px 24px rgba(11,37,69,0.18);}
.verdict .small {color: #d7f5ea; font-size: 0.85rem;}
.verdict .main {font-size: 1.35rem; font-weight: 800; margin-top: 2px;}
.pass {background: #e3f7ee; color: #17945f; border-radius: 999px; padding: 2px 10px; font-weight: 700; font-size: 0.78rem;}
.fail {background: #fdecea; color: var(--red); border-radius: 999px; padding: 2px 10px; font-weight: 700; font-size: 0.78rem;}
.row {padding: 10px 0; border-bottom: 1px solid #e3efec;}
.row:last-child {border-bottom: none;}
.row .q {font-weight: 700; color: var(--navy);}
.row .s {color: #26415e; font-size: 0.92rem; margin-top: 2px;}
.score {font-size: 2rem; font-weight: 800; color: var(--navy);}
.bar {height: 8px; background: #e3efec; border-radius: 999px; overflow: hidden; margin: 6px 0 10px 0;}
.bar div {height: 100%; background: linear-gradient(90deg, var(--teal), var(--mint));}
.badge {display: inline-block; background: var(--mint); color: #fff; border-radius: 999px; padding: 3px 12px;
    font-size: 0.78rem; font-weight: 700;}
.change {background: #fff; border: 1px solid #d3ebe5; border-radius: 14px; padding: 12px 18px; margin-top: 6px;}
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Part B: Placing orders with the waiter (the API)
# ---------------------------------------------------------------------------
@st.cache_data(ttl=600)          # the summary is ready-made, so keep it for 10 minutes
def get_brief():
    return requests.get(f"{API}/kpibrief", timeout=30).json()


@st.cache_data(ttl=300)          # prices: keep for 5 minutes
def get_prices():
    return requests.get(f"{API}/price", timeout=30).json()


def ask_api(question):
    try:
        reply = requests.post(f"{API}/ask", json={"question": question}, timeout=180)
    except requests.RequestException:
        return {"type": "error", "answer": "The app's brain is not reachable right now. Please try again."}
    if reply.status_code != 200:
        return {"type": "error", "answer": reply.json().get("detail", "Something went wrong.")}
    return reply.json()


# ---------------------------------------------------------------------------
# Part C: Small building blocks for cards
# ---------------------------------------------------------------------------
def number_card(card):
    change = f'<div class="{card["mood"]}">{card["arrow"]} {card["change"]} vs last year</div>' if card["change"] else ""
    st.markdown(f"""<div class="card num"><h4>{card['name']}</h4>
        <div class="big">{card['value']}</div>{change}
        <div class="sentence">{card['sentence']}</div>
        <div class="source">Source: {card['source']}</div></div>""", unsafe_allow_html=True)


def trend_line(card):
    """FY24 ₹11,247 Cr → FY25 ₹15,227 Cr → FY26 ₹23,053 Cr"""
    if not card.get("trend"):
        return
    if "million" in card["value"]:
        parts = [f"{year} {value:g} million" for year, value in card["trend"].items()]
    else:
        parts = [f"{year} ₹{abs(value):,.0f} Cr" for year, value in card["trend"].items()]
    st.caption("3 years: " + "  →  ".join(parts))


def cards_named(data, names):
    return [c for c in data["key_numbers"] + data["business"] if c["name"] in names]


def show_numbers(brief, chosen, names, with_trend=True):
    for company in chosen:
        data = brief["companies"][company]
        st.markdown(f'<div class="company">{company}</div>', unsafe_allow_html=True)
        cols = st.columns(max(1, len(cards_named(data, names))))
        for col, card in zip(cols, cards_named(data, names)):
            with col:
                number_card(card)
                if with_trend:
                    trend_line(card)


# ---------------------------------------------------------------------------
# Part D: One function per sidebar button
# ---------------------------------------------------------------------------
def view_summary(brief, chosen):
    st.subheader("CEO summary")
    st.caption(f"{brief['based_on']} · comparing {brief['compares']}")
    for company in chosen:
        data = brief["companies"][company]
        st.markdown(f'<div class="company">{company}</div>'
                    f'<div class="headline">{data["headline"]}</div>', unsafe_allow_html=True)
        cols = st.columns(4)
        for col, card in zip(cols, data["key_numbers"]):
            with col:
                number_card(card)
        left, right = st.columns(2)
        with left:
            st.markdown("**Strengths**\n" + "\n".join(f"- ✅ {s}" for s in data["strengths"]))
        with right:
            st.markdown("**Risks**\n" + "\n".join(f"- ⚠️ {r}" for r in data["risks"]))
        st.divider()


def view_watchouts(brief, chosen):
    st.subheader("Watch out")
    st.caption("Numbers that can fool you at first glance")
    cards = [w for w in brief["watch_outs"] if w["company"] in chosen or w["company"] == "Both"]
    if not cards:
        st.info("Watch-out cards are not ready yet. Run: python -m app.build_watchouts")
    for w in cards:
        points = "".join(f"<li>{p}</li>" for p in w["facts"] + w.get("why", []))
        st.markdown(f"""<div class="card warn"><h4>⚠️ {w['company']}: {w['title']}</h4>
            <ul>{points}</ul><div class="sentence"><b>Tip:</b> {w['tip']}</div></div>""",
                    unsafe_allow_html=True)




def pill(passed):
    return '<span class="pass">✓ Pass</span>' if passed else '<span class="fail">✗ Not yet</span>'


def rec_footer(rec):
    changes = "".join(f"<li>{c}</li>" for c in rec["what_could_change"])
    st.markdown(f'<div class="change"><b>What could change this</b><ul>{changes}</ul></div>', unsafe_allow_html=True)
    st.caption(f"{rec['based_on']} {rec['disclaimer']}")


def rec_verdict(rec):
    st.markdown(f'''<div class="verdict"><div class="small">Based only on the annual reports</div>
        <div class="main">{rec["lean"].replace("Based only on the annual reports, n", "N").replace("Based only on the annual reports, ", "")}</div></div>''',
                unsafe_allow_html=True)


def rec_scorecards(rec, chosen):
    """One scorecard per company, side by side, under the verdict banner."""
    rec_verdict(rec)
    cols = st.columns(len(chosen))
    for col, company in zip(cols, chosen):
        score = rec["score"][company]
        badge = '<span class="badge">Stronger on the reports</span>' if rec["leaning_to"] == company else ""
        rows = "".join(f'''<div class="row"><div class="q">{row["question"]} {pill(row["results"][company]["passed"])}</div>
            <div class="s">{row["results"][company]["sentence"]}</div></div>''' for row in rec["checks"])
        with col:
            st.markdown(f'''<div class="card"><h4>{company}</h4>
                <div class="score">{score} / 4 <span style="font-size:0.9rem;font-weight:600;color:#5b7083">checks passed</span></div>
                <div class="bar"><div style="width:{score * 25}%"></div></div>{badge}{rows}</div>''',
                        unsafe_allow_html=True)
    rec_footer(rec)


def view_recommendation(brief, chosen):
    rec = brief["recommendation"]
    st.subheader("Recommendation")
    rec_scorecards(rec, chosen)


def view_price(chosen):
    prices = get_prices()
    st.subheader("Price check")
    st.caption(f"🏷️ {prices['label']}")
    cols = st.columns(len(chosen))
    for col, company in zip(cols, chosen):
        p = prices["companies"][company]
        with col:
            if p.get("price"):
                mood = "good" if p["change"].startswith("+") else "bad"
                st.markdown(f"""<div class="card"><h4>{company} · {p['ticker']}</h4>
                    <div class="big">{p['price']} <span class="{mood}">{p['arrow']} {p['change']}</span></div>
                    <div class="sentence">{p['sentence']}</div>
                    <div class="source">As of {p['as_of']}, {p['change_note']}</div></div>""",
                            unsafe_allow_html=True)
            else:
                st.info(p["sentence"])
    for note in prices["notes"]:
        st.caption(f"ℹ️ {note}")
    st.caption(prices["source"])


def view_chat():
    for message in st.session_state.chat:
        with st.chat_message(message["role"]):
            st.markdown(message["text"])
            if message.get("sources"):
                st.caption("Sources: " + " · ".join(message["sources"]))


# ---------------------------------------------------------------------------
# Part E: The page itself
# ---------------------------------------------------------------------------
st.session_state.setdefault("view", "home")
st.session_state.setdefault("chat", [])

with st.sidebar:
    st.markdown("### KPIs")
    for name in VIEWS:
        if st.button(name, use_container_width=True):
            st.session_state.view = name
    st.markdown("### Companies")
    chosen = [c for c in COMPANIES if st.checkbox(c, value=True)]
    if st.session_state.view != "home" and st.session_state.chat:
        if st.button("← Back to chat", use_container_width=True):
            st.session_state.view = "home"
            st.rerun()
    if st.session_state.view != "home" or st.session_state.chat:
        if st.button("🏠 Home (start fresh)", use_container_width=True):
            st.session_state.view = "home"
            st.session_state.chat = []
            st.rerun()

if not chosen:
    st.warning("Pick at least one company on the left.")
    st.stop()


def handle_question(question):
    st.session_state.view = "home"
    st.session_state.chat.append({"role": "user", "text": question})
    with st.spinner("Reading the annual reports..."):
        reply = ask_api(question)
    sources = [s["text"] for s in reply.get("sources", [])]
    text = reply["answer"]
    if reply["type"] == "recommendation":
        text += "\n\nClick **Recommendation** on the left to see the 4 checks behind this. " \
                "_For information, not financial advice._"
    st.session_state.chat.append({"role": "assistant", "text": text, "sources": sources})


view = st.session_state.view
try:
    if view == "home":
        st.markdown('<div class="banner"><div class="title">Ask me about Swiggy and Zomato</div>'
                    '<div class="subtitle">Source: annual reports FY25 and FY26</div></div>', unsafe_allow_html=True)
        if not st.session_state.chat:
            cols = st.columns(3)
            for col, suggestion in zip(cols, SUGGESTIONS):
                if col.button(suggestion, use_container_width=True):
                    handle_question(suggestion)
                    st.rerun()
        view_chat()
    else:
        brief = get_brief()
        if view == "CEO summary":
            view_summary(brief, chosen)
        elif view == "Revenue":
            st.subheader("Revenue and orders")
            show_numbers(brief, chosen, ["Revenue", "Order value", "Monthly users"])
            st.caption("Users and orders are counted differently by each company. Compare growth, not size.")
        elif view == "Profit or loss":
            st.subheader("Profit or loss")
            show_numbers(brief, chosen, ["Profit", "Loss"])
        elif view == "Cash and debt":
            st.subheader("Cash and debt")
            show_numbers(brief, chosen, ["Cash and investments", "Loans"])
        elif view == "Watch out":
            view_watchouts(brief, chosen)
        elif view == "Recommendation":
            view_recommendation(brief, chosen)
        elif view == "Price check":
            view_price(chosen)
except requests.RequestException:
    st.error("The app's brain (the API) is not running. Start it with: uvicorn app.main:app")

question = st.chat_input("Ask a question about Swiggy or Zomato...")
if question:
    handle_question(question)
    st.rerun()
