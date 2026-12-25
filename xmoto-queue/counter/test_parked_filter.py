"""python -m unittest test_parked_filter"""
import tempfile
import unittest
from pathlib import Path

from queue_counter import ParkedFilter

LEFT = [[0, .45], [.3, .45], [.36, 1], [0, 1]]


def bike(x, y=470):
    return {"box": [x - 60, y - 200, x + 60, y + 20], "anchor": (x, y)}


class ZoneLimit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.f = ParkedFilter({"parked_filter": {"parked_after_minutes": 30, "zones": [
            {"zone": LEFT, "parked_after_minutes": 5}]}}, str(Path(self.tmp.name) / "t.json"))

    def parked(self, x, t):
        d = [bike(x)]
        self.f.update(d, 900, 506, now=t)
        return d[0]["parked"]

    def test_left_zone_parks_after_five_minutes(self):
        self.assertEqual([self.parked(280, t) for t in (1000, 1120, 1240, 1299, 1300)],
                         [False, False, False, False, True])

    def test_queue_area_keeps_thirty_minutes(self):
        got = [self.parked(500, 1000 + 60 * i) for i in range(31)]
        self.assertEqual(got.index(True), 30)

    def test_moving_restarts_the_clock(self):
        self.parked(100, 1000)
        self.assertFalse(self.parked(280, 1290))
        self.assertFalse(self.parked(280, 1400))

    def test_restart_keeps_the_clock(self):
        import time
        now = time.time()
        self.parked(280, now - 290)
        self.f = ParkedFilter({"parked_filter": {"zones": [{"zone": LEFT, "parked_after_minutes": 5}]}},
                              str(self.f.state_file))
        self.assertFalse(self.parked(280, now - 150))
        self.assertTrue(self.parked(280, now + 11))


if __name__ == "__main__":
    unittest.main()
