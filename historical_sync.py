import json
import requests
import feedparser
import random
from openai import OpenAI
from youtube_transcript_api import YouTubeTranscriptApi
from datetime import datetime, timezone, timedelta
import pytz
import os
import time

# --- Configuration (Read from Environment Variables) ---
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
    
    # --- Japan / Domestic News (RSS) ---
    {"name": "日本経済新聞", "type": "rss", "url": "https://news.google.com/rss/search?q=%E6%97%A5%E6%9C%AC%E7%B5%8C%E6%B8%88%E6%96%B0%E8%81%9E&hl=ja&gl=JP&ceid=JP:ja"},
    {"name": "Reuters Japan", "type": "rss", "url": "https://assets.wor.jp/rss/rdf/reuters/top.rdf"},
    {"name": "Bloomberg Japan", "type": "rss", "url": "https://assets.wor.jp/rss/rdf/bloomberg/markets.rdf"},
    {"name": "ダイヤモンドZAi", "type": "rss", "url": "https://news.yahoo.co.jp/rss/media/dzai/all.xml"},
    {"name": "東洋経済オンライン", "type": "rss", "url": "https://toyokeizai.net/list/feed/header"},
    {"name": "Investing.com Japan", "type": "rss", "url": "https://jp.investing.com/rss/news_1.rss"},
    {"name": "マネビバ (MONEY PLUS)", "type": "rss", "url": "https://news.yahoo.co.jp/rss/media/moneyplus/all.xml"},
    {"name": "Finasee (フィナシー)", "type": "rss", "url": "https://news.yahoo.co.jp/rss/media/finasee/all.xml"},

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
        dt = None
        try:
            dt = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
        except:
            dt = datetime.strptime(date_str, '%a, %d %b %Y %H:%M:%S %z')
        if dt:
            return dt.astimezone(JST).isoformat()
    except:
        pass
    return datetime.now(JST).isoformat()

def is_duplicate(url):
    """Check Notion if the URL is already registered."""
    headers = {
        "Authorization": f"Bearer {NOTION_API_KEY}",
        "Notion-Version": "2022-06-28",
        "Content-Type": "application/json"
    }
    filter_payload = {"filter": {"property": "動画URL", "url": {"equals": url}}}
    response = requests.post(f"https://api.notion.com/v1/databases/{NOTION_DB_ID}/query", headers=headers, json=filter_payload)
    if response.status_code == 200:
        return len(response.json().get("results", [])) > 0
    return False

def get_transcript(video_id):
    """Fetch transcript with randomized delay and basic retry to avoid blocking."""
    try:
        # Small random delay before each transcript fetch
        time.sleep(random.uniform(2, 5))
        ts = YouTubeTranscriptApi.fetch_transcript(video_id, languages=['en', 'ja'])
        return " ".join([e['text'] for e in ts])
    except Exception as e:
        print(f"    [Transcript unavailable] {video_id}: {e}")
        return None

def analyze_content_with_retry(text, source_name, media_type, max_retries=3):
    """Gemini analysis with retry logic and multi-language support."""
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
      "title_jp": "内容のタイトル",
      "markets": ["市場"],
      "categories": ["種類"],
      "asset_classes": ["アセット"],
      "market_sentiment": "強気/弱気/中立",
      "core_message": "要約",
      "actionable_advice": "アクション",
      "freshness": "鮮度",
      "importance": "★★★★★",
      "keywords": "ワード"
    }}
    """
    
    for i in range(max_retries):
        try:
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
        except Exception as e:
            if "429" in str(e) or "quota" in str(e).lower():
                wait_time = (i + 1) * 10
                print(f"  [Rate Limit Hit] Waiting {wait_time}s before retry...")
                time.sleep(wait_time)
            else:
                print(f"  [API Error] {e}")
                if i == max_retries - 1: raise e
                time.sleep(5)
    return None

def push_to_notion(data, url, source, media_type, published_at):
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
    if resp.status_code != 200:
        print(f"    -> Notion Error ({resp.status_code}): {resp.text}")
    return resp.status_code == 200

def run_historical_sync():
    print("=== Historical Sync Started (Limit: 100 entries/feed) ===")
    youtube_fetch_count = 0
    
    for item in WATCH_LIST:
        print(f"\nScanning: {item['name']}")
        feed_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={item['id']}" if item["type"] == "youtube" else item["url"]
        feed = feedparser.parse(feed_url)
        
        # Increase limit to 100 for large-scale sync
        entries = feed.entries[:100]
        entries.reverse()
        
        for entry in entries:
            url = entry.link
            if is_duplicate(url):
                print(f"  [Skip] Already in Notion: {entry.title}")
                continue
            
            print(f"  [Process] Found historical content: {entry.title}")
            
            # 1. Randomized sleep between every item to avoid IP blocking (3-8 seconds)
            time.sleep(random.uniform(3, 8))
            
            # Content Acquisition
            content_text = ""
            if item["type"] == "youtube":
                video_id = entry.yt_videoid if hasattr(entry, 'yt_videoid') else url.split("v=")[-1]
                transcript = get_transcript(video_id)
                youtube_fetch_count += 1
                content_text = transcript if transcript else f"TITLE: {entry.title}\nDESC: {entry.get('summary', '')}"
                
                # 2. Cool-down period after every 15 YouTube transcripts
                if youtube_fetch_count % 15 == 0:
                    wait_mins = random.randint(3, 5)
                    print(f"  [Cool-down] Fetched {youtube_fetch_count} transcripts. Waiting {wait_mins} mins to avoid YouTube block...")
                    time.sleep(wait_mins * 60)
            else:
                content_text = f"TITLE: {entry.title}\nSUMMARY: {entry.get('summary', '')}"
            
            # Analysis with Rate Limit mitigation
            try:
                media_label = "Video" if item["type"] == "youtube" else "Article"
                analysis = analyze_content_with_retry(content_text, item["name"], media_label)
                
                if analysis:
                    publish_date = entry.published if hasattr(entry, 'published') else datetime.now().isoformat()
                    published_jst = normalize_to_jst(publish_date)
                    
                    if push_to_notion(analysis, url, item["name"], media_label, published_jst):
                        print(f"    -> Success: Synced.")
                    else:
                        print(f"    -> Failed: Notion error.")
                
            except Exception as e:
                print(f"    -> Error: {e}")

if __name__ == "__main__":
    if not all([NOTION_API_KEY, NOTION_DB_ID, OPENAI_API_KEY]):
        print("Error: Missing environment variables. Please export NOTION_API_KEY, NOTION_DB_ID, and OPENAI_API_KEY.")
    else:
        run_historical_sync()
