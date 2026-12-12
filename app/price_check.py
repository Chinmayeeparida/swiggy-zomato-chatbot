"""
Step 7B: The price check card. Today's share price from the stock market.

This is EXTRA information. It is NOT used in the recommendation, which is based
only on the annual reports. The price is fetched live each time (not saved),
because it changes every minute while the market is open.

Run:  python -m app.price_check
"""

import yfinance as yf

TICKERS = {"Eternal (Zomato)": "ETERNAL.NS", "Swiggy": "SWIGGY.NS"}   # .NS = listed on NSE
BUDGET = 10_000   # "what does ₹10,000 buy?"


def get_prices() -> dict:
    cards = {}
    for company, ticker in TICKERS.items():
        try:
            # Closing prices of the last few trading days (today's live price while the market is open)
            closes = yf.Ticker(ticker).history(period="5d")["Close"].dropna()
            price, before = float(closes.iloc[-1]), float(closes.iloc[-2])
            change = (price - before) / before * 100
            as_of = closes.index[-1].strftime("%d %b %Y")
            cards[company] = {
                "ticker": ticker,
                "price": f"₹{price:,.2f}",
                "change": f"{change:+.1f}%",
                "change_note": "since the previous trading day",
                "as_of": as_of,
                "arrow": "↑" if change > 0 else "↓" if change < 0 else "",
                "shares_for_budget": int(BUDGET // price),
                "sentence": f"₹{BUDGET:,} buys about {int(BUDGET // price)} shares",
            }
        except Exception:
            cards[company] = {"ticker": ticker, "price": None,
                              "sentence": "Live price is not available right now. Please try again later."}
    return {
        "label": "Extra · not used in recommendation",
        "companies": cards,
        "notes": ["A cheaper share price does not mean a cheaper company. It only depends on how many shares exist.",
                  "Price-to-profit (P/E) is not meaningful here: Swiggy makes a loss, and Eternal's profit is small."],
        "source": "Live price from NSE via Yahoo Finance (may be delayed by a few minutes)",
    }


if __name__ == "__main__":
    result = get_prices()
    print(result["label"])
    for company, card in result["companies"].items():
        print(f"  {company} ({card['ticker']}): {card['price']} {card.get('arrow', '')} "
              f"{card.get('change', '')} (as of {card.get('as_of', '-')})  {card['sentence']}")
    for note in result["notes"]:
        print(f"  Note: {note}")
    print(f"  {result['source']}")
