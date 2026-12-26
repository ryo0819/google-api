"""yda.py のテスト（標準ライブラリの unittest だけで動く。API には接続しない）。

実行方法:
    python -m unittest discover -s tests -v
"""

import csv
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import yda  # noqa: E402

BASE_URL = "https://www.youtube.com/watch?v=abc"


def make_item(text):
    return {"snippet": {"topLevelComment": {"snippet": {"textDisplay": text}}}}


class ExtractTimestampTest(unittest.TestCase):
    def test_minutes_and_seconds(self):
        self.assertEqual(
            yda.extract_timestamp("1:23 ここ好き", BASE_URL),
            ("1:23", f"{BASE_URL}&t=83s"),
        )

    def test_hours(self):
        self.assertEqual(
            yda.extract_timestamp("1:02:03 のところ", BASE_URL),
            ("1:02:03", f"{BASE_URL}&t=3723s"),
        )

    def test_no_timestamp(self):
        self.assertEqual(yda.extract_timestamp("最高", BASE_URL), ("該当なし", "該当なし"))


class SanitizeCsvCellTest(unittest.TestCase):
    def test_formula_is_escaped(self):
        for value in ["=HYPERLINK(\"http://x\")", "+1", "-1+2", "@SUM(A1)", "\tx"]:
            self.assertEqual(yda.sanitize_csv_cell(value), "'" + value)

    def test_normal_text_is_unchanged(self):
        self.assertEqual(yda.sanitize_csv_cell("1:23 いいね"), "1:23 いいね")


class WriteToCsvTest(unittest.TestCase):
    def test_writes_sanitized_rows(self):
        rows = [{"comment": "=1+1", "scene_timestamp": "該当なし", "link": "該当なし"}]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "out.csv")
            yda.write_to_csv(rows, path)
            with open(path, encoding="utf-8", newline="") as f:
                written = list(csv.DictReader(f))
        self.assertEqual(written[0]["comment"], "'=1+1")


class GetAllCommentsTest(unittest.TestCase):
    def test_follows_next_page_token(self):
        pages = [
            {"items": [make_item("0:10 a")], "nextPageToken": "p2"},
            {"items": [make_item("b")]},
        ]
        youtube = mock.MagicMock()
        youtube.commentThreads.return_value.list.return_value.execute.side_effect = pages

        with mock.patch.object(yda.googleapiclient.discovery, "build", return_value=youtube):
            data = yda.get_all_comments("key", "abc")

        self.assertEqual([d["comment"] for d in data], ["0:10 a", "b"])
        self.assertEqual(data[0]["link"], f"{BASE_URL}&t=10s")
        tokens = [c.kwargs["pageToken"] for c in youtube.commentThreads.return_value.list.call_args_list]
        self.assertEqual(tokens, [None, "p2"])


class MainTest(unittest.TestCase):
    def test_requires_api_key(self):
        with mock.patch.dict(os.environ, {}, clear=True), redirect_stderr(io.StringIO()):
            self.assertEqual(yda.main(["abc"]), 1)

    def test_rejects_unsafe_video_id(self):
        with mock.patch.dict(os.environ, {"YOUTUBE_API_KEY": "dummy"}), \
                mock.patch.object(yda, "get_all_comments") as get_all, \
                redirect_stderr(io.StringIO()):
            self.assertEqual(yda.main(["../../etc/x"]), 1)
            self.assertEqual(yda.main(["abc\n"]), 1)
        get_all.assert_not_called()


if __name__ == "__main__":
    unittest.main()
