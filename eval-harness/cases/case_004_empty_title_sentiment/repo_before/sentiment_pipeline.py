def build_sentiment_input(news_item):
    title = news_item.get("title", "")
    return title.strip()
