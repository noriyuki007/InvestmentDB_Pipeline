import os
import requests
import json
import time
import subprocess
from openai import OpenAI

# Try to load .env if available for local execution
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# --- Configuration ---
NOTION_API_KEY = os.getenv("NOTION_API_KEY")
NOTION_DB_ID = os.getenv("NOTION_DB_ID")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

client = OpenAI(api_key=OPENAI_API_KEY)

def get_high_priority_items(limit=10):
    """Fetch unposted Star 5 items from Notion."""
    headers = {
        "Authorization": f"Bearer {NOTION_API_KEY}",
        "Notion-Version": "2022-06-28",
        "Content-Type": "application/json"
    }
    
    # Filter for 星5 (★★★★★) and not yet posted to X
    filter_payload = {
        "filter": {
            "and": [
                {"property": "重要度", "select": {"equals": "★★★★★"}},
                {"property": "X投稿済み", "checkbox": {"equals": False}}
            ]
        },
        "sorts": [{"property": "公開日時", "direction": "descending"}],
        "page_size": limit
    }
    
    response = requests.post(f"https://api.notion.com/v1/databases/{NOTION_DB_ID}/query", headers=headers, json=filter_payload)
    if response.status_code == 200:
        return response.json().get("results", [])
    else:
        print(f"Error fetching Notion: {response.text}")
        return []

def mark_as_posted(page_id):
    """Update Notion entry to mark as posted."""
    headers = {
        "Authorization": f"Bearer {NOTION_API_KEY}",
        "Notion-Version": "2022-06-28",
        "Content-Type": "application/json"
    }
    payload = {"properties": {"X投稿済み": {"checkbox": True}}}
    requests.patch(f"https://api.notion.com/v1/pages/{page_id}", headers=headers, json=payload)

def generate_x_post(item):
    """Refine Notion data into a compelling X post using OpenAI."""
    props = item["properties"]
    title_raw = props["タイトル"]["title"][0]["text"]["content"]
    core_msg_raw = props["結論・コアメッセージ"]["rich_text"][0]["text"]["content"]
    advice_raw = props["初心者向けアクション"]["rich_text"][0]["text"]["content"]
    
    category = "ニュース"
    try:
        if props.get("情報の種類") and props["情報の種類"].get("multi_select"):
            category = props["情報の種類"]["multi_select"][0]["name"]
    except Exception:
        pass

    system_prompt = """
    You are a professional financial analyst and influencer on X (Twitter).
    Role: Create a clear, high-impact post based on the input financial intelligence.
    Language: Japanese (high-quality, professional yet engaging).
    
    FORMAT RULES:
    1. Start with a hook (e.g., 【重要ニュース】, 【市場分析】).
    2. Summarize the core conclusion simply.
    3. Provide a clear "Action" for investors.
    4. Use 1-2 relevant emojis.
    5. Max 140 Japanese characters total.
    6. Include 2-3 relevant hashtags (e.g., #投資 #新NISA).
    """
    
    user_content = f"Title: {title_raw}\nCore Message: {core_msg_raw}\nAction Plan: {advice_raw}\nCategory: {category}"
    
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content}
        ],
        temperature=0.7,
        max_tokens=200
    )
    
    return response.choices[0].message.content.strip()

def copy_to_clipboard(text):
    """Mac: pbcopyを使ってクリップボードにコピー"""
    try:
        process = subprocess.Popen('pbcopy', env={'LANG': 'en_US.UTF-8'}, stdin=subprocess.PIPE)
        process.communicate(text.encode('utf-8'))
        print("\n✅ ポスト内容をクリップボードにコピーしました！ (Cmd+VでXに貼り付け可能)")
    except Exception as e:
        print(f"\n⚠️ クリップボードへのコピーに失敗しました (手動でコピーしてください): {e}")

def run_manual_post():
    print("=== 🚀 X 手動投稿サポートツール ===")
    
    if not NOTION_API_KEY or not OPENAI_API_KEY:
        print("エラー: NOTION_API_KEY, NOTION_DB_ID, OPENAI_API_KEY が環境変数に設定されていません。")
        print(".envファイルを作成して設定してください。")
        return

    items = get_high_priority_items(limit=10) # 一度に最大10件取得
    if not items:
        print("🎉 投稿待ちの星5アイテムが見つかりませんでした。すべて完了しています！")
        return

    print(f"📝 {len(items)}件の投稿候補が見つかりました。\n")

    for i, item in enumerate(items):
        print(f"[{i+1}/{len(items)}] AIで投稿テキストを生成中...")
        try:
            post_text = generate_x_post(item)
            
            print("\n" + "=" * 40)
            print(post_text)
            print("=" * 40)
            
            copy_to_clipboard(post_text)
            
            while True:
                validation = input("\n👉 Xへ投稿完了しましたか？\n[y]=投稿完了マークをつける [s]=スキップ [q]=終了: ").strip().lower()
                if validation == 'y':
                    print("🔄 Notion側で「投稿済み」マークをつけています...")
                    mark_as_posted(item["id"])
                    print("✅ Notion側で投稿済みマークをつけました！\n")
                    break
                elif validation == 'q':
                    print("🏁 プログラムを終了します。お疲れ様でした！")
                    return
                elif validation == 's':
                    print("⏭️ このアイテムをスキップしました。\n")
                    break
                else:
                    print("❌ y, s, q のいずれかを入力してください。")
                    
        except Exception as e:
            print(f"❌ エラーが発生しました: {e}")
            break

if __name__ == "__main__":
    run_manual_post()
