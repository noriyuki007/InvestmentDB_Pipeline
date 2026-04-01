import os
import requests
import json
import time
import random
import tweepy
from openai import OpenAI

# --- Configuration ---
NOTION_API_KEY = os.getenv("NOTION_API_KEY")
NOTION_DB_ID = os.getenv("NOTION_DB_ID")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# X API Credentials
X_API_KEY = os.getenv("X_API_KEY")
X_API_SECRET = os.getenv("X_API_SECRET")
X_ACCESS_TOKEN = os.getenv("X_ACCESS_TOKEN")
X_ACCESS_SECRET = os.getenv("X_ACCESS_SECRET")

client = OpenAI(api_key=OPENAI_API_KEY)

def get_high_priority_items(limit=6):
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
    category = props["情報の種類"]["multi_select"][0]["name"] if props["情報の種類"]["multi_select"] else "ニュース"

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

def run_x_auto_post():
    print("=== X Auto-Post Process Started ===")
    
    # Check for keys
    if not all([X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_SECRET]):
        print("Error: Missing X API Credentials. Post skipped.")
        return

    # 1. Authentic X Client (v2)
    try:
        x_client = tweepy.Client(
            consumer_key=X_API_KEY,
            consumer_secret=X_API_SECRET,
            access_token=X_ACCESS_TOKEN,
            access_token_secret=X_ACCESS_SECRET
        )
    except Exception as e:
        print(f"Failed to authenticate with X: {e}")
        return

    # 2. Get items to post (Slot limit: 6)
    items = get_high_priority_items(limit=6)
    if not items:
        print("No new high-priority (Star 5) items found to post.")
        return

    print(f"Found {len(items)} items to post in this slot.")

    # 3. Process and post each
    for i, item in enumerate(items):
        try:
            print(f"  [{i+1}/{len(items)}] Generating post content...")
            post_text = generate_x_post(item)
            
            # Post to X
            print(f"    - Posting: {post_text[:50]}...")
            x_client.create_tweet(text=post_text)
            
            # Mark in Notion
            mark_as_posted(item["id"])
            print(f"    -> Success: Posted and marked in Notion.")
            
            # Anti-spam delay (45-90 seconds)
            if i < len(items) - 1:
                delay = random.randint(45, 90)
                print(f"    -> Sleeping {delay}s...")
                time.sleep(delay)
                
        except Exception as e:
            print(f"    -> Failed to process item: {e}")

if __name__ == "__main__":
    run_x_auto_post()
