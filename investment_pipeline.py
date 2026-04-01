import json
import requests
import feedparser
import random
import time
from openai import OpenAI
from youtube_transcript_api import YouTubeTranscriptApi
from datetime import datetime, timezone, timedelta
import pytz
import os

# --- Configuration (Read from Environment Variables for Security) ---
NOTION_API_KEY = os.getenv("NOTION_API_KEY")
NOTION_DB_ID = os.getenv("NOTION_DB_ID")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

WATCH_LIST = [
    # --- Global / US Sources (English Content) ---
    {"name": "CNBC Television", "type": "youtube", "id": "UCvJJ_dzjPrnTXbxpPnmS17g"},
    {"name": "Yahoo Finance (US)", "type": "youtube", "id": "UCEAZeUIe50jnB_SSsRYsi8A"},
    {"name": "Reuters", "type": "youtube", "id": "UCqnbDFdCpuN8CMEg0VuEBqA"},
    {"name": "ARK Invest", "type": "youtube", "id": "UC9Iu_SIsyAtTe_pLzBvG_qQ"},
    {"name": "WSJ (The Wall Street Journal)", "type": "youtube", "id": "UCBwBaH6f_S0fO-lYp-J8GAA"},
    {"name": "CNBC Top News", "type": "rss", "url": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=401&id=10000311"},
    {"name": "Seeking Alpha", "type": "rss", "url": "https://seekingalpha.com/market_news.xml"},
    {"name": "Financial Times", "type": "rss", "url": "https://www.ft.com/?format=rss"},
    {"name": "WSJ Markets", "type": "rss", "url": "https://feeds.a.dj.com/rss/RSSMarketsMain.xml"},
    {"name": "NYT Business", "type": "rss", "url": "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml"},
    {"name": "BBC Business", "type": "rss", "url": "http://feeds.bbci.co.uk/news/business/rss.xml"},
    {"name": "CNN Business", "type": "rss", "url": "http://rss.cnn.com/rss/edition_business.rss"},
    {"name": "CoinTelegraph (Global)", "type": "rss", "url": "https://cointelegraph.com/rss"},
    
    # --- Japan / Domestic News (RSS) ---
    {"name": "日本経済新聞", "type": "rss", "url": "https://news.google.com/rss/search?q=%E6%97%A5%E6%9C%AC%E7%B5%8C%E6%B8%88%E6%96%B0%E8%81%9E&hl=ja&gl=JP&ceid=JP:ja"},
    {"name": "Reuters Japan", "type": "rss", "url": "https://assets.wor.jp/rss/rdf/reuters/top.rdf"},
    {"name": "Bloomberg Japan", "type": "rss", "url": "https://assets.wor.jp/rss/rdf/bloomberg/markets.rdf"},
    {"name": "ダイヤモンドZAi", "type": "rss", "url": "https://news.yahoo.co.jp/rss/media/dzai/all.xml"},
    {"name": "東洋経済オンライン", "type": "rss", "url": "https://toyokeizai.net/list/feed/header"},
    {"name": "Investing.com Japan", "type": "rss", "url": "https://jp.investing.com/rss/news_1.rss"},
    {"name": "マネビバ (MONEY PLUS)", "type": "rss", "url": "https://news.yahoo.co.jp/rss/media/moneyplus/all.xml"},
    {"name": "Finasee (フィナシー)", "type": "rss", "url": "https://news.yahoo.co.jp/rss/media/finasee/all.xml"},
    {"name": "Yahoo!ニュース ビジネス", "type": "rss", "url": "https://news.yahoo.co.jp/rss/topics/business.xml"},
    {"name": "FISCO（フィスコ）", "type": "rss", "url": "https://news.yahoo.co.jp/rss/media/fisco/all.xml"},
    {"name": "CoinDesk Japan", "type": "rss", "url": "https://news.yahoo.co.jp/rss/media/coindesk/all.xml"},
    {"name": "ITmedia ビジネス", "type": "rss", "url": "https://news.yahoo.co.jp/rss/media/it_business/all.xml"},

    # --- Japan / Analysis & specialized (YouTube) ---
    {"name": "後藤達也 (YouTube)", "type": "youtube", "id": "UCeLeyHAaZJb4tm0cAMxc60Q"},
    {"name": "PIVOT", "type": "youtube", "id": "UC2iBbSKP7sBvYm2X8W5q4Jg"},
    {"name": "テレ東BIZ", "type": "youtube", "id": "UCC22P0P46H7_vjO04eG-QvA"},
    {"name": "エミンチャンネル", "type": "youtube", "id": "UCW9U9rN6Qn29zL49nE15Uog"},
    {"name": "高橋ダン", "type": "youtube", "id": "UCFXl12dZUPs7MLy_dMkMZYw"},
    {"name": "お金のまなびば！", "type": "youtube", "id": "UCVx4SuP1joFQXoqK5JFUmsg"},
    {"name": "両学長 リベラルアーツ大学", "type": "youtube", "id": "UC67Wr_9pA4I0glIxDt_Cpyw"},
    {"name": "大河内薫マネリテ大学", "type": "youtube", "id": "UCs7rJz4WvRVd0-PbXKiBi2Q"},
    {"name": "本田の本棚", "type": "youtube", "id": "UCzTbix5plC6aK09UtWfM_Pg"},
    {"name": "節約オタクふゆこ", "type": "youtube", "id": "UC7Uc7ZmNOt_sPLFl7ZM83iQ"},
    {"name": "トウシル (楽天証券)", "type": "youtube", "id": "UC5BiTvy2Ni2MyigJPspjhOA"},
    {"name": "米国株 ぱんさん", "type": "youtube", "id": "UC-3yS19v_L5I8X8S8_tX5kA"}
]

# Configure APIs
client = OpenAI(api_key=OPENAI_API_KEY)
JST = pytz.timezone('Asia/Tokyo')

def normalize_to_jst(date_str):
    """Normalize various date formats from RSS/Atom to JST ISO string."""
    try:
        # Try different common formats
        dt = None
        # format: 2026-03-30T10:00:00+00:00 (Atom/YouTube)
        try:
            dt = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
        except:
            # format: Mon, 30 Mar 2026 10:00:00 +0000 (RSS 2.0)
            dt = datetime.strptime(date_str, '%a, %d %b %Y %H:%M:%S %z')
        
        if dt:
            return dt.astimezone(JST).isoformat()
    except Exception as e:
        # Fallback if parsing fails
        pass
    return datetime.now(JST).isoformat()

def is_duplicate(url):
    """Check Notion if the URL is already registered."""
    headers = {
        "Authorization": f"Bearer {NOTION_API_KEY}",
        "Notion-Version": "2022-06-28",
        "Content-Type": "application/json"
    }
    filter_payload = {
        "filter": {
            "property": "動画URL",
            "url": {"equals": url}
        }
    }
    response = requests.post(f"https://api.notion.com/v1/databases/{NOTION_DB_ID}/query", headers=headers, json=filter_payload)
    if response.status_code == 200:
        results = response.json().get("results", [])
        return len(results) > 0
    return False

def get_transcript(video_id):
    """Fetch transcript, return None if unavailable."""
    try:
        ts = YouTubeTranscriptApi().fetch(video_id, languages=['en', 'ja'])
        return " ".join([e.text for e in ts])
    except:
        return None

def analyze_content(text, source_name, media_type):
    """Gemini analysis with strict schema and multi-language support."""
    system_prompt = f"""
    You are a professional financial analyst. Analyze the following {media_type} content from {source_name}.
    Output ONLY a JSON object in Japanese.

    TRANSLATION RULE:
    If the content is in English, translate it to high-quality Japanese.
    Analyze the impact specifically for Japanese investors (e.g., JPY fluctuations, Nikkei 225 impact).

    STRICT CATEGORIZATION RULES:
    1. Info Category: ["マクロ経済・市場動向", "ファンダメンタルズ分析", "テクニカル分析", "企業情報・ニュース", "投資哲学・知識", "投資心理学", "情報リテラシー"]
    2. Target Markets: ["日本市場", "米国市場", "欧州市場", "中国・アジア市場", "新興国市場", "FX / 為替", "コモディティ"]
    3. Asset Classes: ["日本株", "米国株", "オルカン", "S&P500", "ナスダック", "債券", "ゴールド", "仮想通貨", "個別株", "投資信託"]
    4. Freshness: ["超速報・即実行", "短期トレンド", "中長期・知識"]
    5. Importance: 5段階の星 ("★", "★★", "★★★", "★★★★", "★★★★★")

    OUTPUT STYLE:
    - core_message: 背景理由を含めた核心的結論（150字程度）。海外情報の場合は日本市場への影響を必ず含むこと。
    - actionable_advice: 日本の投資家が取るべき具体的行動（150-200字程度）。

    JSON Schema:
    {{
      "title_jp": "魅力的な日本語タイトル",
      "markets": ["市場ラベル"],
      "categories": ["種類ラベル"],
      "asset_classes": ["アセットラベル"],
      "market_sentiment": "強気/弱気/中立",
      "core_message": "要約本文",
      "actionable_advice": "具体的アドバイス",
      "freshness": "鮮度ラベル",
      "importance": "★★★★★",
      "keywords": "重要キーワード"
    }}
    """
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Content:\n{text}"}
        ],
        temperature=0.0,
        response_format={"type": "json_object"}
    )
    return json.loads(response.choices[0].message.content)

def push_to_notion(data, url, source, media_type, published_at):
    """Push analysis result to Notion."""
    headers = {
        "Authorization": f"Bearer {NOTION_API_KEY}",
        "Content-Type": "application/json",
        "Notion-Version": "2022-06-28"
    }
    payload = {
        "parent": {"database_id": NOTION_DB_ID},
        "properties": {
            "タイトル": {"title": [{"text": {"content": data["title_jp"]}}]},
            "情報ソース": {"select": {"name": source}},
            "メディア種別": {"select": {"name": media_type}},
            "動画URL": {"url": url},
            "ターゲット市場": {"multi_select": [{"name": m} for m in data["markets"]]},
            "アセットクラス": {"multi_select": [{"name": a} for a in data["asset_classes"]]},
            "情報の種類": {"multi_select": [{"name": c} for c in data["categories"]]},
            "市場センチメント": {"select": {"name": data["market_sentiment"]}},
            "結論・コアメッセージ": {"rich_text": [{"text": {"content": ", ".join(data["core_message"]) if isinstance(data["core_message"], list) else data["core_message"]}}]},
            "初心者向けアクション": {"rich_text": [{"text": {"content": ", ".join(data["actionable_advice"]) if isinstance(data["actionable_advice"], list) else data["actionable_advice"]}}]},
            "情報の鮮度": {"select": {"name": data["freshness"]}},
            "重要度": {"select": {"name": data["importance"]}},
            "キーワード": {"rich_text": [{"text": {"content": ", ".join(data["keywords"]) if isinstance(data["keywords"], list) else data["keywords"]}}]},
            "公開日時": {"date": {"start": published_at}},
            "更新日時": {"date": {"start": datetime.now(JST).isoformat()}}
        }
    }
    resp = requests.post("https://api.notion.com/v1/pages", headers=headers, json=payload)
    return resp.status_code == 200

def run_pipeline():
    for item in WATCH_LIST:
        print(f"\n--- Checking {item['name']} ---")
        feed_url = ""
        if item["type"] == "youtube":
            feed_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={item['id']}"
        else:
            feed_url = item["url"]
        
        feed = feedparser.parse(feed_url)
        
        # Determine limit based on source type (Increased to 30 for higher density)
        if item["type"] == "youtube":
            entries = feed.entries[:2] # Strict limit for YouTube protection
        else:
            entries = feed.entries[:30] # High density discovery for RSS
            
        for entry in entries:
            url = entry.link
            if is_duplicate(url):
                print(f"Skipping (Already registered): {entry.title}")
                continue
            
            print(f"New Content found: {entry.title}")
            
            # Content Acquisition & Fallback logic
            content_text = ""
            if item["type"] == "youtube":
                # Random delay to prevent YouTube rate blocks
                time.sleep(random.uniform(3, 5))
                video_id = entry.yt_videoid if hasattr(entry, 'yt_videoid') else url.split("v=")[-1]
                transcript = get_transcript(video_id)
                if transcript:
                    content_text = transcript
                    print("Status: Transcript acquired.")
                else:
                    # Fallback: Use Title and Description
                    desc = entry.media_description if hasattr(entry, 'media_description') else ""
                    content_text = f"TITLE: {entry.title}\nDESCRIPTION: {desc}"
                    print("Status: Transcript unavailable. Using Metadata fallback.")
            else:
                content_text = f"TITLE: {entry.title}\nSUMMARY: {entry.get('summary', '')}"
                print("Status: RSS Article acquired.")
            
            # Analysis
            try:
                media_label = "Video" if item["type"] == "youtube" else "Article"
                analysis = analyze_content(content_text, item["name"], media_label)
                
                # Date Normalization
                published_jst = normalize_to_jst(entry.published if hasattr(entry, 'published') else datetime.now().isoformat())
                
                # Push
                if push_to_notion(analysis, url, item["name"], media_label, published_jst):
                    print(f"Success: Synced to Notion.")
                else:
                    print(f"Error: Failed to push to Notion.")
            except Exception as e:
                print(f"Error processing {entry.title}: {e}")

if __name__ == "__main__":
    run_pipeline()
