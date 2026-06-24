from stockanalytic.news import aggregate_sentiment, keyword_sentiment
from stockanalytic.signals import score_stock


def test_keyword_sentiment_positive():
    s = keyword_sentiment("Company beats earnings, shares surge to record high")
    assert s is not None and s > 0.5


def test_keyword_sentiment_negative():
    s = keyword_sentiment("Stock plunges on lawsuit and downgrade; analysts warn of losses")
    assert s is not None and s < -0.5


def test_keyword_sentiment_neutral_is_none():
    assert keyword_sentiment("The company held its annual shareholder meeting today") is None
    assert keyword_sentiment("") is None


def test_aggregate_uses_title_and_body():
    items = [
        {"title": "Earnings beat", "body": "Revenue surged and profit rose to a record."},
        {"title": "Analyst upgrade", "body": ""},
    ]
    assert aggregate_sentiment(items) > 0


def test_news_sentiment_moves_score():
    feats = {"price": 100, "sma50": 99, "sma200": 95, "rsi": 50, "macd_hist": 0.1}
    fund = {"trailingPE": 20}
    base = score_stock(feats, fund, news_sentiment=None).score
    bad = score_stock(feats, fund, news_sentiment=-1.0).score
    good = score_stock(feats, fund, news_sentiment=1.0).score
    assert bad < base < good


def test_news_factor_recorded():
    result = score_stock({"price": 100}, {}, news_sentiment=-0.8)
    assert any(f.name == "news" for f in result.factors)
    assert result.bearish_reasons
