"""予約時刻を大きく過ぎた行を、出さずに飛ばす（2026-12-11 統括：止まっていた投稿の再開で、まとめて出ないように）。"""
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from threads_bot.cli import skip_late
from threads_bot.queue import load_queue, select_due
from threads_bot.state import State

JST = ZoneInfo("Asia/Tokyo")


class 遅れTest(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        q = self.d / "queue.jsonl"
        rows = [
            {"id": "old", "text": "一週間前", "scheduled_at": "2026-12-04T12:00:00+09:00"},
            {"id": "late3h", "text": "3時間前", "scheduled_at": "2026-12-11T09:00:00+09:00"},
            {"id": "late1h", "text": "1時間前", "scheduled_at": "2026-12-11T11:00:00+09:00"},
            {"id": "future", "text": "これから", "scheduled_at": "2026-12-11T15:00:00+09:00"},
            {"id": "done", "text": "出した", "scheduled_at": "2026-12-04T10:00:00+09:00"},
        ]
        q.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        self.items = load_queue(q, timezone="Asia/Tokyo")
        self.state = State.load(self.d / "posted.json")
        self.state.record("done", post_id="1")
        self.now = datetime(2026, 12, 11, 12, 0, tzinfo=JST)

    def test_2時間より前は飛ばし_近いものは出す(self):
        skipped = skip_late(self.items, self.state, now=self.now, max_late=timedelta(minutes=120))
        self.assertEqual({i.id for i in skipped}, {"old", "late3h"})
        due = select_due(self.items, self.state.posted_ids | self.state.skipped_ids, now=self.now, limit=5)
        self.assertEqual([i.id for i in due], ["late1h"])

    def test_設定が無ければ今までどおり(self):
        self.assertEqual(skip_late(self.items, self.state, now=self.now, max_late=None), [])
        due = select_due(self.items, self.state.posted_ids | self.state.skipped_ids, now=self.now, limit=5)
        self.assertEqual([i.id for i in due], ["old", "late3h", "late1h"])

    def test_飛ばした印は保存され_postedには入らない(self):
        skip_late(self.items, self.state, now=self.now, max_late=timedelta(minutes=120))
        self.state.save()
        raw = json.loads((self.d / "posted.json").read_text(encoding="utf-8"))
        self.assertEqual(set(raw["posted"]), {"done"})
        self.assertEqual(set(raw["skipped"]), {"old", "late3h"})
        again = State.load(self.d / "posted.json")
        self.assertEqual(again.skipped_ids, {"old", "late3h"})
        self.assertEqual(skip_late(self.items, again, now=self.now, max_late=timedelta(minutes=120)), [])


if __name__ == "__main__":
    unittest.main()
