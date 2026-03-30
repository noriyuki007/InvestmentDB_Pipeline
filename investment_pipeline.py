import json
import requests
import feedparser
import google.generativeai as genai
from youtube_transcript_api import YouTubeTranscriptApi
from datetime import datetime, timezone, timedelta
import pytz
import os

# --- Configuration (Read from Environment Variables for Security) ---
NOTION_API_KEY = os.getenv("NOTION_API_KEY")
NOTION_DB_ID = os.getenv("NOTION_DB_ID")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

WATCH_LIST = [
    # --- YouTube Channels ---
    {"name": "後藤達也 (YouTube)", "type": "youtube", "id": "UCeLeyHAaZJb4tm0cAMxc60Q"},
    {"name": "Bloomberg Tech", "type": "youtube", "id": "UCrM7B7_vPBV_BNis7HuySgA"},
    {"name": "高橋ダン", "type": "youtube", "id": "UCFXl12dZUPs7MLy_dMkMZYw"},
    {"name": "PIVOT", "type": "youtube", "id": "UC2iBbSKP7sBvYm2X8W5q4Jg"},
    {"name": "テレ東BIZ", "type": "youtube", "id": "UCC22P0P46H7_vjO04eG-QvA"},
    {"name": "エミンチャンネル", "type": "youtube", "id": "UCW9U9rN6Qn29zL49nE15Uog"},
    {"name": "トウシル (楽天証券)", "type": "youtube", "id": "UC5BiTvy2Ni2MyigJPspjhOA"},
    {"name": "米国株 ぱんさん", "type": "youtube", "id": "UC-3yS19v_L5I8X8S8_tX5kA"},
    
    # --- RSS Feeds ---
    {"name": "TradingView", "type": "rss", "url": "https://jp.tradingview.com/feed/"},
    {"name": "日経新聞 (キーワード)", "type": "rss", "url": "https://news.google.com/rss/search?q=%E6%97%A5%E6%9C%AC%E7%B5%8C%E6%B8%88%E6%96%B0%E8%81%9E&hl=ja&gl=JP&ceid=JP:ja"},
    {"name": "米国株 (キーワード)", "type": "rss", "url": "https://news.google.com/rss/search?q=%E7%B1%B3%E5%9B%BD%E6%A0%AA&hl=ja&gl=JP&ceid=JP:ja"},
    {"name": "CoinDesk Japan", "type": "rss", "url": "https://www.coindeskjapan.com/feed/"},
    {"name": "Investing.com", "type": "rss", "url": "https://jp.investing.com/rss/news.rss"}
]

# Configure APIs
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel('gemini-flash-latest')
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
        print(f"Date parsing error for {date_str}: {e}")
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
        ts = YouTubeTranscriptApi().fetch(video_id, languages=['ja', 'en'])
        return " ".join([e.text for e in ts])
    except:
        return None

def analyze_content(text, source_name, media_type):
    """Gemini analysis with strict schema."""
    system_prompt = f"""
    You are a professional financial analyst. Analyze the following {media_type} content from {source_name}.
    Output ONLY a JSON object in Japanese.

    STRICT CATEGORIZATION RULES:
    1. Info Category: Select 1-2 from: ["マクロ経済・市場動向", "ファンダメンタルズ分析", "テクニカル分析", "企業情報・ニュース", "投資哲学・知識"]
    2. Target Markets: ["FX（為替）", "株式（米国株・日本株等）", "暗号資産（仮想通貨）", "先物・コモディティ"]
    3. Asset Classes: ["米国株", "日本株", "S&P500インデックスファンド", "個別株", "高配当株", "不動産", "コモディティ", "仮想通貨", "金", "債券"]
    4. Freshness: ["超速報・即実行", "短期トレンド", "中長期・知識"]

    OUTPUT STYLE:
    - core_message: 背景理由を含めた核心的結論（150字程度）。
    - actionable_advice: 初心者が取るべき具体的行動、設定、注意点（150-200字程度）。

    JSON:
    {{
      "title_jp": "内容のタイトル",
      "markets": ["市場"],
      "categories": ["種類"],
      "asset_classes": ["アセット"],
      "market_sentiment": "強気/弱気/中立",
      "core_message": "要約",
      "actionable_advice": "アクション",
      "freshness": "鮮度",
      "importance": "★★★",
      "keywords": "ワード"
    }}
    """
    config = genai.types.GenerationConfig(temperature=0.0, response_mime_type="application/json")
    response = model.generate_content(f"{system_prompt}\n\nContent:\n{text}", generation_config=config)
    return json.loads(response.text)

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
            "公開日時": {"date": {"start": published_at}}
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
        # Check latest 2 entries to avoid overload
        for entry in feed.entries[:2]:
            url = entry.link
            if is_duplicate(url):
                print(f"Skipping (Already registered): {entry.title}")
                continue
            
            print(f"New Content found: {entry.title}")
            
            # Content Acquisition & Fallback logic
            content_text = ""
            if item["type"] == "youtube":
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
