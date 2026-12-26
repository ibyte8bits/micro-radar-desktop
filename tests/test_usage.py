import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from micro_radar_desktop.usage import FLIGHTAWARE_MONTHLY_LIMIT, UsageCounter


class UsageTests(unittest.TestCase):
    def test_monthly_counter_persists_and_rolls_with_month(self):
        clock = {"now": datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "usage.json"
            counter = UsageCounter(path=path, clock=lambda: clock["now"])
            self.assertEqual(counter.current(), 0)
            self.assertEqual(counter.increment(), 1)
            self.assertEqual(counter.increment(), 2)
            self.assertEqual(counter.current(), 2)
            self.assertIn("2 / 1000", counter.summary())
            self.assertEqual(FLIGHTAWARE_MONTHLY_LIMIT, 1000)

            reloaded = UsageCounter(path=path, clock=lambda: clock["now"])
            self.assertEqual(reloaded.current(), 2)

            clock["now"] = datetime(2027, 1, 1, 0, 0, tzinfo=timezone.utc)
            self.assertEqual(counter.current(), 0)
            self.assertEqual(counter.increment(), 1)
            self.assertEqual(counter.month_key(), "2027-01")

            raw = path.read_text(encoding="utf-8")
            self.assertIn("2026-12", raw)
            self.assertIn("2027-01", raw)


if __name__ == "__main__":
    unittest.main()
