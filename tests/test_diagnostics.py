# -*- coding: utf-8 -*-
import unittest

from m60studio.core.diagnostics import (
    ApmMeter,
    ChatterDetector,
    ChatterTracker,
    RolloverTracker,
    TimingRecorder,
)


class ChatterDetectorTest(unittest.TestCase):
    def test_default_threshold_and_first_press(self):
        d = ChatterDetector()
        self.assertEqual(d.threshold_ms, 50.0)
        r = d.down("A", 1000.0)
        self.assertTrue(r.accepted)
        self.assertIsNone(r.interval_ms)
        self.assertFalse(r.suspicious)

    def test_chatter_requires_up_between_down(self):
        d = ChatterDetector()
        d.down("A", 1000.0)
        repeat = d.down("A", 1010.0)
        self.assertFalse(repeat.accepted)
        self.assertFalse(repeat.suspicious)

    def test_down_up_down_below_threshold_is_suspicious(self):
        d = ChatterDetector()
        d.down("A", 1000.0)
        d.up("A")
        r = d.down("A", 1030.0)
        self.assertTrue(r.accepted)
        self.assertAlmostEqual(r.interval_ms, 30.0)
        self.assertTrue(r.suspicious)

    def test_interval_equal_to_threshold_is_not_suspicious(self):
        d = ChatterDetector()
        d.down("A", 1000.0)
        d.up("A")
        r = d.down("A", 1050.0)
        self.assertFalse(r.suspicious)

    def test_repeat_flag_ignored_and_does_not_update_timestamp(self):
        d = ChatterDetector()
        d.down("A", 1000.0)
        d.up("A")
        r = d.down("A", 1010.0, repeat=True)
        self.assertFalse(r.accepted)
        r2 = d.down("A", 1020.0)
        self.assertTrue(r2.accepted)
        # 重复事件不刷新 last_down:1020 - 1000 = 20ms
        self.assertAlmostEqual(r2.interval_ms, 20.0)

    def test_threshold_bounds_and_clearing(self):
        d = ChatterDetector()
        self.assertFalse(d.set_threshold(9.9))
        self.assertFalse(d.set_threshold(100.1))
        self.assertFalse(d.set_threshold(float("nan")))
        self.assertFalse(d.set_threshold(True))
        self.assertFalse(d.set_threshold("50"))
        self.assertEqual(d.threshold_ms, 50.0)

        d.down("A", 1000.0)
        d.up("A")
        self.assertTrue(d.set_threshold(20.0))
        self.assertEqual(d.threshold_ms, 20.0)
        r = d.down("A", 1030.0)
        # 修改阈值清空旧时间戳:30ms 本身 >= 20ms 且无历史可比
        self.assertIsNone(r.interval_ms)
        self.assertFalse(r.suspicious)

    def test_clear_resets_pressed_and_history(self):
        d = ChatterDetector()
        d.down("A", 1000.0)
        d.clear()
        r = d.down("A", 1010.0)
        self.assertTrue(r.accepted)
        self.assertIsNone(r.interval_ms)

    def test_keys_are_independent(self):
        d = ChatterDetector()
        d.down("A", 1000.0)
        d.up("A")
        r = d.down("B", 1010.0)
        self.assertIsNone(r.interval_ms)
        self.assertFalse(r.suspicious)


class ChatterTrackerTest(unittest.TestCase):
    def test_counts_only_accepted_presses(self):
        d = ChatterDetector()
        t = ChatterTracker()
        self.assertIsNotNone(t.record("A", d.down("A", 1000.0), 1000.0, 50.0))
        self.assertIsNone(t.record("A", d.down("A", 1005.0), 1005.0, 50.0))  # 重复按下被拒绝
        stat = t.get("A")
        self.assertEqual(stat.presses, 1)
        self.assertEqual(stat.count, 0)

        d.up("A")
        r = d.down("A", 1020.0)
        stat = t.record("A", r, 1020.0, 50.0)
        self.assertEqual(stat.presses, 2)
        self.assertEqual(stat.count, 1)
        self.assertAlmostEqual(stat.min_interval_ms, 20.0)
        self.assertAlmostEqual(stat.max_interval_ms, 20.0)
        self.assertEqual(stat.first_time_ms, 1020.0)
        self.assertEqual(len(stat.recent), 1)
        self.assertEqual(stat.recent[0].threshold_ms, 50.0)

    def test_min_max_and_recent_limit(self):
        d = ChatterDetector()
        t = ChatterTracker(recent_limit=3)
        ts = 1000.0
        t.record("A", d.down("A", ts), ts, 50.0)
        intervals = [40.0, 20.0, 30.0, 10.0]
        for iv in intervals:
            d.up("A")
            ts += iv
            t.record("A", d.down("A", ts), ts, 50.0)
        stat = t.get("A")
        self.assertEqual(stat.presses, 5)
        self.assertEqual(stat.count, 4)
        self.assertAlmostEqual(stat.min_interval_ms, 10.0)
        self.assertAlmostEqual(stat.max_interval_ms, 40.0)
        self.assertEqual([e.interval_ms for e in stat.recent], [20.0, 30.0, 10.0])
        self.assertEqual(t.chatter_keys(), ["A"])

    def test_clear(self):
        d = ChatterDetector()
        t = ChatterTracker()
        d.down("A", 1.0)
        t.record("A", d.down("A", 1.0), 1.0, 50.0)
        t.clear()
        self.assertIsNone(t.get("A"))
        self.assertEqual(t.chatter_keys(), [])


class TimingRecorderTest(unittest.TestCase):
    def test_down_up_pairing(self):
        rec = TimingRecorder()
        rec.add("A", True, 100.0)
        rec.add("A", True, 110.0)   # 重复 down 忽略
        rec.add("A", False, 150.0)
        lanes = rec.lanes(200.0, 1000.0)
        self.assertEqual(len(lanes), 1)
        self.assertEqual(len(lanes[0].rows), 1)
        self.assertEqual(lanes[0].rows[0].start_ms, 100.0)
        self.assertEqual(lanes[0].rows[0].end_ms, 150.0)

    def test_up_without_down_creates_no_visible_lane(self):
        rec = TimingRecorder()
        rec.add("A", False, 100.0)
        self.assertEqual(rec.lanes(200.0, 1000.0), [])

    def test_open_row_extends_and_interrupt(self):
        rec = TimingRecorder()
        rec.add("A", True, 100.0)
        lane = rec.lanes(500.0, 1000.0)[0]
        self.assertIsNone(lane.rows[0].end_ms)
        rec.interrupt_all(500.0)
        row = rec.lanes(600.0, 1000.0)[0].rows[0]
        self.assertEqual(row.end_ms, 500.0)
        self.assertTrue(row.interrupted)

    def test_prune_keeps_window(self):
        rec = TimingRecorder(keep_ms=40000.0)
        rec.add("A", True, 0.0)
        rec.add("A", False, 10.0)
        rec.add("B", True, 30000.0)
        rec.prune(50000.0)
        keys = [l.key for l in rec.lanes(50000.0, 40000.0)]
        self.assertEqual(keys, ["B"])

    def test_lanes_filter_and_clear(self):
        rec = TimingRecorder()
        rec.add("A", True, 0.0)
        rec.add("A", False, 10.0)
        rec.add("B", True, 9000.0)
        lanes = rec.lanes(10000.0, 5000.0)
        self.assertEqual([l.key for l in lanes], ["B"])
        rec.clear()
        self.assertEqual(rec.lanes(10000.0, 5000.0), [])


class RolloverTrackerTest(unittest.TestCase):
    def test_peak_and_waiting(self):
        r = RolloverTracker("1234567890")
        snap = r.start()
        self.assertFalse(snap.waiting)
        for k in "123456":
            snap = r.down(k)
        self.assertEqual(snap.peak, 6)
        self.assertEqual(snap.current, 6)
        self.assertEqual(set(snap.keys), set("123456"))
        snap = r.down("Q")  # 非目标键不计入
        self.assertEqual(snap.current, 6)

    def test_start_while_holding_waits_for_release(self):
        r = RolloverTracker("1234567890")
        r.down("1")
        snap = r.start()
        self.assertTrue(snap.waiting)
        self.assertEqual(snap.peak, 0)
        r.down("2")
        self.assertEqual(r.snapshot().peak, 0)
        r.up("1")
        self.assertTrue(r.snapshot().waiting)
        snap = r.up("2")
        self.assertFalse(snap.waiting)
        snap = r.down("3")
        self.assertEqual(snap.peak, 1)

    def test_blur_pauses_and_resume(self):
        r = RolloverTracker("1234567890")
        r.start()
        r.down("1")
        r.down("2")
        snap = r.blur()
        self.assertTrue(snap.paused)
        self.assertEqual(snap.current, 0)
        r.down("3")  # 暂停期间不累计
        self.assertEqual(r.snapshot().peak, 2)
        snap = r.resume()
        self.assertFalse(snap.paused)
        self.assertTrue(snap.waiting)   # 3 仍按住,需先松开
        r.down("4")
        self.assertEqual(r.snapshot().peak, 2)
        r.up("3")
        self.assertTrue(r.snapshot().waiting)
        r.up("4")
        self.assertFalse(r.snapshot().waiting)
        r.down("5")
        self.assertEqual(r.snapshot().peak, 2)

    def test_repeat_and_stop(self):
        r = RolloverTracker("1234567890")
        r.start()
        r.down("1")
        snap = r.down("1", repeat=True)
        self.assertEqual(snap.peak, 1)
        snap = r.stop()
        self.assertFalse(snap.active)
        r.down("2")
        self.assertEqual(r.snapshot().peak, 1)

    def test_reset(self):
        r = RolloverTracker("1234567890")
        r.start()
        r.down("1")
        r.down("2")
        r.reset()
        self.assertEqual(r.snapshot().peak, 0)
        self.assertTrue(r.snapshot().waiting)
        r.up("1")
        r.up("2")
        self.assertFalse(r.snapshot().waiting)

    def test_clear(self):
        r = RolloverTracker("1234567890")
        r.start()
        r.down("1")
        r.down("2")
        snap = r.clear()
        self.assertFalse(snap.active)
        self.assertFalse(snap.waiting)
        self.assertEqual(snap.peak, 0)
        self.assertEqual(snap.current, 0)
        self.assertEqual(snap.keys, ())


class ApmMeterTest(unittest.TestCase):
    def test_rate_at_window(self):
        a = ApmMeter()
        self.assertEqual(a.rate_at(0.0), 0)
        for i in range(5):
            a.record(1000.0 + i)
        self.assertEqual(a.rate_at(1005.0), 60)   # 5 次 / 5 秒 * 60
        self.assertEqual(a.rate_at(6006.0), 0)    # 已滑出 5 秒窗口
        a.reset()
        self.assertEqual(a.rate_at(7000.0), 0)


if __name__ == "__main__":
    unittest.main()
