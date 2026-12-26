import argparse
import csv
import os
import sys

import googleapiclient.discovery
import regex as re

# コメントに含まれる「1:23」「1:02:03」形式のタイムスタンプ
TIMESTAMP_PATTERN = re.compile(r'\b(?:(\d+):)?([0-5]?\d):([0-5]\d)\b')

# YouTube の動画IDに使われる文字（ファイル名にも使うので、それ以外は受け付けない）
VIDEO_ID_PATTERN = re.compile(r'[A-Za-z0-9_-]+')

# 表計算ソフトで開いたときに数式として解釈される先頭文字
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def extract_timestamp(comment_text: str, base_url: str) -> tuple:
    """
    コメントから最初のタイムスタンプを取り出し、その時刻へのリンクを作る。

    Returns:
        tuple: (タイムスタンプ文字列, リンク)。見つからなければ ("該当なし", "該当なし")
    """
    match = TIMESTAMP_PATTERN.search(comment_text)
    if not match:
        return "該当なし", "該当なし"

    # タイムスタンプを秒数に変換
    groups = match.groups()
    hours = int(groups[0]) if groups[0] else 0
    minutes = int(groups[1])
    seconds = int(groups[2])
    total_seconds = hours * 3600 + minutes * 60 + seconds

    # YouTubeの該当シーンへのリンクを作成
    return match.group(0), f"{base_url}&t={total_seconds}s"


def sanitize_csv_cell(value: str) -> str:
    """
    Excel などで開いたときに、コメントが数式として実行されないようにする
    （CSV インジェクション対策）。数式として解釈される文字で始まる値の先頭に ' を付ける。
    """
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def get_all_comments(api_key: str, video_id: str) -> list:
    """
    指定された動画IDのすべてのコメントを取得する関数。

    Args:
        api_key (str): YouTube Data APIのAPIキー
        video_id (str): コメントを取得したい動画のID

    Returns:
        list: 全てのコメントを格納したリスト
    """

    # YouTube Data APIクライアントを構築
    youtube = googleapiclient.discovery.build(
        "youtube",
        "v3",
        developerKey=api_key
    )

    comments_data = []
    next_page_token = None
    # YouTubeのベースURL
    BASE_URL = f"https://www.youtube.com/watch?v={video_id}"

    while True:
        try:
            # コメントスレッドリストAPIを呼び出し
            request = youtube.commentThreads().list(
                part="snippet",
                videoId=video_id,
                textFormat="plainText",
                maxResults=100,  # 1ページあたりの最大取得件数（最大100）
                pageToken=next_page_token
            )
            response = request.execute()

            # レスポンスからコメントを抽出
            for item in response["items"]:
                comment_text = item["snippet"]["topLevelComment"]["snippet"]["textDisplay"]

                # コメントからタイムスタンプを抽出
                scene_timestamp, link = extract_timestamp(comment_text, BASE_URL)

                comments_data.append({
                    "comment": comment_text,
                    "scene_timestamp": scene_timestamp,
                    "link": link
                })

            # 次のページトークンを取得
            if "nextPageToken" in response:
                next_page_token = response["nextPageToken"]
            else:
                # nextPageTokenが存在しない場合、最後のページに到達
                break
        except Exception as e:
            print(f"エラーが発生しました（ここまでに取得できたコメントだけを返します）: {e}", file=sys.stderr)
            break

    return comments_data


def write_to_csv(data, filename="youtube_comments.csv"):
    """
    コメントデータをCSVファイルに書き出す関数

    Args:
        data (list): コメントと抽出したタイムスタンプを格納した辞書のリスト
        filename (str): 出力するCSVファイル名
    """
    if not data:
        print("出力するデータがありません")
        return

    fieldnames = ["comment", "scene_timestamp", "link"]

    with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()

        for row in data:
            writer.writerow({key: sanitize_csv_cell(value) for key, value in row.items()})


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="YouTube 動画のコメントを取得し、タイムスタンプ付きで CSV に保存します。"
    )
    parser.add_argument("video_id", help="コメントを取得したい動画のID（例: dQw4w9WgXcQ）")
    args = parser.parse_args(argv)

    # APIキーはソースコードに書かず、環境変数から読み込む
    api_key = os.environ.get("YOUTUBE_API_KEY", "")
    if not api_key:
        print("環境変数 YOUTUBE_API_KEY に YouTube Data API の APIキーを設定してください", file=sys.stderr)
        return 1

    if not VIDEO_ID_PATTERN.fullmatch(args.video_id):
        print("動画IDには英数字・ハイフン・アンダースコアだけを指定してください", file=sys.stderr)
        return 1

    all_comments_data = get_all_comments(api_key, args.video_id)

    write_to_csv(all_comments_data, f"comments_in_{args.video_id}.csv")
    return 0


# --- 使用例 ---
# YOUTUBE_API_KEY=<APIキー> python yda.py <動画ID>
if __name__ == "__main__":
    sys.exit(main())
