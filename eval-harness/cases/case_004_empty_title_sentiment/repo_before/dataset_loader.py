def normalize_news_item(raw_item):
    return {
        "title": raw_item.get("title", ""),
        "body": raw_item.get("body", ""),
        "source": raw_item.get("source", "unknown"),
    }


def should_keep_item(news_item):
    return bool(news_item.get("source"))
