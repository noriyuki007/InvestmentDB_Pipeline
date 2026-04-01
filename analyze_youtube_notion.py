import json
import requests
from youtube_transcript_api import YouTubeTranscriptApi
from openai import OpenAI
from datetime import datetime
import os

# Configuration (Read from Environment Variables)
NOTION_API_KEY = os.getenv("NOTION_API_KEY")
NOTION_DB_ID = os.getenv("NOTION_DB_ID")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

client = OpenAI(api_key=OPENAI_API_KEY)

def get_video_transcript(video_id):
    try:
        transcript = YouTubeTranscriptApi().fetch(video_id, languages=['ja', 'en'])
        return " ".join([entry.text for entry in transcript])
    except Exception as e:
        print(f"Error fetching transcript: {e}")
        return ""

def analyze_content(transcript, channel_name):
    system_prompt = """
    You are a professional financial analyst. Analyze the transcript and output ONLY a JSON object in Japanese.
    
    STRICT CATEGORIZATION RULES:
    1. Info Category: Select 1-2 from: ["マクロ経済・市場動向", "ファンダメンタルズ分析", "テクニカル分析", "企業情報・ニュース", "投資哲学・知識", "投資心理学", "情報リテラシー"]
    2. Target Markets: Select from: ["FX（為替）", "株式（米国株・日本株等）", "暗号資産（仮想通貨）", "先物・コモディティ"]
    3. Asset Classes: Select from: ["米国株", "日本株", "S&P500インデックスファンド", "個別株", "高配当株", "不動産", "コモディティ", "仮想通貨", "金", "債券"]
    4. Freshness: Select from: ["超速報・即実行（数時間〜本日）", "短期トレンド（数日〜1週間）", "中長期・知識（1ヶ月以上〜永続的）"]
    5. Importance: 5段階の星 ("★", "★★", "★★★", "★★★★", "★★★★★")

    OUTPUT STYLE:
    - core_message: 背景や理由を含め、論理的に150文字程度で記述してください。
    - actionable_advice: 初心者が次に取るべき具体的な行動、推奨される設定や注意点を150-200文字程度で具体的に記述してください。
    
    JSON SCHEMA:
    {
      "title_jp": "動画タイトル",
      "markets": ["市場カテゴリ"],
      "categories": ["情報の種類"],
      "asset_classes": ["アセットクラスのリスト"],
      "market_sentiment": "強気/弱気/中立",
      "core_message": "詳細な結論（150字程度）",
      "actionable_advice": "具体的なアクション案（150-200字程度）",
      "freshness": "情報の鮮度",
      "importance": "★〜★★★★★のいずれか",
      "keywords": "重要ワード"
    }
    """
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Transcript:\n{transcript}"}
        ],
        temperature=0.0,
        response_format={"type": "json_object"}
    )
    return json.loads(response.choices[0].message.content)

def push_to_notion(data, url, source, video_date):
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
            "動画URL": {"url": url},
            "ターゲット市場": {"multi_select": [{"name": m} for m in data["markets"]]},
            "アセットクラス": {"multi_select": [{"name": a} for a in data["asset_classes"]]},
            "情報の種類": {"multi_select": [{"name": c} for c in data["categories"]]},
            "市場センチメント": {"select": {"name": data["market_sentiment"]}},
            "結論・コアメッセージ": {"rich_text": [{"text": {"content": data["core_message"]}}]},
            "初心者向けアクション": {"rich_text": [{"text": {"content": data["actionable_advice"]}}]},
            "情報の鮮度": {"select": {"name": data["freshness"]}},
            "重要度": {"select": {"name": data["importance"]}},
            "キーワード": {"rich_text": [{"text": {"content": data["keywords"]}}]},
            "公開日時": {"date": {"start": video_date}}
        }
    }
    response = requests.post("https://api.notion.com/v1/pages", headers=headers, json=payload)
    if response.status_code == 200:
        print("Notion update successful.")
    else:
        print(f"Failed to push to Notion: {response.status_code}")
        print(response.text)

# Execution
video_id = "GwxeSRcNP6A"
# For this specific video, we found the upload date is 2024-12-29
upload_date = "2024-12-29" 
video_url = f"https://www.youtube.com/watch?v={video_id}"

text = get_video_transcript(video_id)
if text:
    print(f"Transcript fetched for {video_id}. Analyzing with Asset Class and URL inclusion...")
    result = analyze_content(text, "バフェット太郎")
    print(f"Analysis result: {json.dumps(result, ensure_ascii=False, indent=2)}")
    push_to_notion(result, video_url, "バフェット太郎", upload_date)
else:
    print("Failed to fetch transcript.")
