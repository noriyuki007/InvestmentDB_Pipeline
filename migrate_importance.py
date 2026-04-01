import os
import requests
import time

# --- 設定 ---
NOTION_API_KEY = os.getenv("NOTION_API_KEY")
NOTION_DB_ID = os.getenv("NOTION_DB_ID")

if not NOTION_API_KEY or not NOTION_DB_ID:
    print("エラー: 環境変数 NOTION_API_KEY または NOTION_DB_ID が設定されていません。")
    exit(1)

headers = {
    "Authorization": f"Bearer {NOTION_API_KEY}",
    "Notion-Version": "2022-06-28",
    "Content-Type": "application/json"
}

def map_importance(old_val):
    """
    古い重要度表記を新しい5段階の星（空の星なし）にマッピングします。
    """
    if not old_val:
        return None
        
    # すでに新しいフォーマット（1〜5文字の星）の場合はスキップ
    if old_val in ["★", "★★", "★★★", "★★★★", "★★★★★"]:
        return None
        
    # マッピングロジック
    # 1. 以前の「空の星あり」フォーマットからの変換
    if old_val == "★★★★★": return "★★★★★"
    if old_val == "★★★★☆": return "★★★★"
    if old_val == "★★★☆☆": return "★★★"
    if old_val == "★★☆☆☆": return "★★"
    if old_val == "★☆☆☆☆": return "★"
    
    # 2. さらに古いテキスト形式などのフォールバック
    if "★★★" in old_val:
        return "★★★"
    elif "★★" in old_val:
        return "★★"
    elif "★" in old_val:
        return "★"
    
    return "★★★" # 判定不能な場合のデフォルト

def get_all_pages():
    pages = []
    url = f"https://api.notion.com/v1/databases/{NOTION_DB_ID}/query"
    has_more = True
    next_cursor = None
    
    print("Notionからデータを取得中...")
    while has_more:
        payload = {}
        if next_cursor:
            payload["start_cursor"] = next_cursor
            
        res = requests.post(url, headers=headers, json=payload)
        if res.status_code != 200:
            print(f"データ取得エラー: {res.text}")
            break
            
        data = res.json()
        pages.extend(data.get("results", []))
        has_more = data.get("has_more", False)
        next_cursor = data.get("next_cursor", None)
        
    return pages

def update_page_importance(page_id, old_val, new_val):
    url = f"https://api.notion.com/v1/pages/{page_id}"
    payload = {
        "properties": {
            "重要度": {
                "select": {"name": new_val}
            }
        }
    }
    res = requests.patch(url, headers=headers, json=payload)
    if res.status_code == 200:
        print(f"  [成功] 更新完了: '{old_val}' -> '{new_val}'")
    else:
        print(f"  [失敗] 更新エラー (ID: {page_id}): {res.text}")

def main():
    pages = get_all_pages()
    print(f"合計 {len(pages)} 件のページが見つかりました。")
    
    updated_count = 0
    for page in pages:
        props = page.get("properties", {})
        
        # 「重要度」プロパティの取得（select型を想定）
        importance_prop = props.get("重要度", {}).get("select")
        old_val = importance_prop.get("name") if importance_prop else None
        print(f"  - Current value: {old_val}")
        
        new_val = map_importance(old_val)
        
        if new_val:
            # タイトルの取得（ログ出力用）
            title_prop = props.get("タイトル", {}).get("title", [])
            title = title_prop[0].get("text", {}).get("content", "無題") if title_prop else "無題"
            
            print(f"処理中: {title[:20]}...")
            update_page_importance(page["id"], old_val, new_val)
            updated_count += 1
            # Notion APIのレート制限を考慮して少し待機
            time.sleep(0.3)
            
    print(f"\n完了しました！ 合計 {updated_count} 件のデータを更新しました。")

if __name__ == "__main__":
    main()
