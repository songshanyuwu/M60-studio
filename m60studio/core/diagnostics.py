# -*- coding: utf-8 -*-
"""键盘诊断内核(纯逻辑,不依赖 Qt)。

对照 zFrontier 键盘测试器整理出的行为:

- ChatterDetector: 同一按键两次按下(down→up→down)间隔 < 阈值(默认 50ms,
  可调 10-100ms)即标记为疑似连击;按键仍处于按下/系统 repeat 时忽略。
- ChatterTracker: 按按键累计按下次数、疑似连击次数、间隔范围、最近记录。
- TimingRecorder: 每键的按下/释放时间段,供多按键时序图绘制(保留 40s)。
- RolloverTracker: N 键无冲测试状态机(目标键为数字行 1-0)。
- ApmMeter: 最近 5 秒内的每分钟击键数。
"""
import math
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional, Tuple

THRESHOLD_MIN_MS = 10.0
THRESHOLD_MAX_MS = 100.0
THRESHOLD_DEFAULT_MS = 50.0

TIMING_KEEP_MS = 40000.0
APM_WINDOW_MS = 5000.0


def _is_valid_threshold(value) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value) and THRESHOLD_MIN_MS <= value <= THRESHOLD_MAX_MS


@dataclass(frozen=True)
class DownResult:
    accepted: bool
    interval_ms: Optional[float] = None
    suspicious: bool = False


class ChatterDetector:
    """抖动(连击)判定。调用方传入单调时钟毫秒值。"""

    def __init__(self, threshold_ms: float = THRESHOLD_DEFAULT_MS):
        self._threshold_ms = float(threshold_ms)
        self._pressed = set()
        self._last_down: Dict[str, float] = {}

    @property
    def threshold_ms(self) -> float:
        return self._threshold_ms

    def set_threshold(self, value) -> bool:
        """设置判定阈值,非法值(非数字/越界)返回 False 且不生效。

        与参考页一致:修改阈值会清空上一次按下时间,避免旧间隔误判。
        """
        if not _is_valid_threshold(value):
            return False
        self._threshold_ms = float(value)
        self._last_down.clear()
        return True

    def down(self, key: str, ts_ms: float, repeat: bool = False) -> DownResult:
        if repeat or key in self._pressed:
            return DownResult(False)
        self._pressed.add(key)
        prev = self._last_down.get(key)
        interval = None if prev is None else ts_ms - prev
        self._last_down[key] = ts_ms
        suspicious = interval is not None and 0.0 <= interval < self._threshold_ms
        return DownResult(True, interval, suspicious)

    def up(self, key: str) -> None:
        self._pressed.discard(key)

    def clear(self) -> None:
        self._pressed.clear()
        self._last_down.clear()


@dataclass(frozen=True)
class ChatterEvent:
    time_ms: float          # 展示用时间戳(页面传墙上时钟毫秒)
    interval_ms: float
    threshold_ms: float


@dataclass
class KeyChatterStat:
    key: str
    presses: int = 0
    count: int = 0
    min_interval_ms: float = math.inf
    max_interval_ms: float = 0.0
    first_time_ms: Optional[float] = None
    last_event: Optional[ChatterEvent] = None
    recent: List[ChatterEvent] = field(default_factory=list)
    recent_limit: int = 8


class ChatterTracker:
    """按按键汇总的抖动统计。"""

    def __init__(self, recent_limit: int = 8):
        self._stats: Dict[str, KeyChatterStat] = {}
        self._recent_limit = recent_limit

    def record(self, key: str, result: DownResult, time_ms: float,
               threshold_ms: float) -> Optional[KeyChatterStat]:
        """只记录被接收的按下事件(与参考页一致)。"""
        if not result.accepted:
            return None
        stat = self._stats.get(key)
        if stat is None:
            stat = KeyChatterStat(key=key, recent_limit=self._recent_limit)
            self._stats[key] = stat
        stat.presses += 1
        if result.suspicious and result.interval_ms is not None:
            event = ChatterEvent(time_ms, result.interval_ms, threshold_ms)
            stat.count += 1
            stat.min_interval_ms = min(stat.min_interval_ms, event.interval_ms)
            stat.max_interval_ms = max(stat.max_interval_ms, event.interval_ms)
            if stat.first_time_ms is None:
                stat.first_time_ms = time_ms
            stat.last_event = event
            stat.recent.append(event)
            if len(stat.recent) > stat.recent_limit:
                del stat.recent[:-stat.recent_limit]
        return stat

    def get(self, key: str) -> Optional[KeyChatterStat]:
        return self._stats.get(key)

    def all(self) -> Dict[str, KeyChatterStat]:
        return self._stats

    def chatter_keys(self) -> List[str]:
        return [k for k, s in self._stats.items() if s.count > 0]

    def clear(self) -> None:
        self._stats.clear()


@dataclass
class TimingRow:
    start_ms: float
    end_ms: Optional[float] = None
    interrupted: bool = False


@dataclass
class TimingLane:
    key: str
    rows: List[TimingRow]


class TimingRecorder:
    """每键按下/释放时间段,用于按键时序图。"""

    def __init__(self, keep_ms: float = TIMING_KEEP_MS):
        self._keep_ms = keep_ms
        self._rows: Dict[str, List[TimingRow]] = {}

    def add(self, key: str, pressed: bool, ts_ms: float) -> None:
        rows = self._rows.setdefault(key, [])
        if pressed:
            if rows and rows[-1].end_ms is None:
                return  # 已经处于按下状态(重复 down)
            rows.append(TimingRow(start_ms=ts_ms))
        else:
            if rows and rows[-1].end_ms is None:
                rows[-1].end_ms = ts_ms

    def prune(self, now_ms: float) -> None:
        cutoff = now_ms - self._keep_ms
        for key in list(self._rows):
            rows = [r for r in self._rows[key] if r.end_ms is None or r.end_ms >= cutoff]
            if rows:
                self._rows[key] = rows
            else:
                del self._rows[key]

    def interrupt_all(self, now_ms: float) -> None:
        """关闭所有仍处于按下状态的段(停止/失焦时调用)。"""
        for rows in self._rows.values():
            if rows and rows[-1].end_ms is None:
                rows[-1].end_ms = now_ms
                rows[-1].interrupted = True

    def lanes(self, now_ms: float, window_ms: float) -> List[TimingLane]:
        start = now_ms - window_ms
        result: List[TimingLane] = []
        for key, rows in self._rows.items():
            visible = [
                r for r in rows
                if r.start_ms <= now_ms and (r.end_ms is None or r.end_ms >= start)
            ]
            if visible:
                result.append(TimingLane(key=key, rows=visible))
        return result

    def clear(self) -> None:
        self._rows.clear()


@dataclass(frozen=True)
class RolloverSnapshot:
    active: bool
    paused: bool
    waiting: bool
    peak: int
    current: int
    keys: Tuple[str, ...]


class RolloverTracker:
    """N 键无冲测试状态机:统计同时按住的目标键峰值。"""

    def __init__(self, targets: Tuple[str, ...]):
        self._targets = frozenset(targets)
        self._pressed = set()
        self._active = False
        self._paused = False
        self._waiting = False
        self._peak = 0

    def snapshot(self) -> RolloverSnapshot:
        running = self._active and not self._paused and not self._waiting
        return RolloverSnapshot(
            active=self._active,
            paused=self._paused,
            waiting=self._waiting,
            peak=self._peak,
            current=len(self._pressed) if running else 0,
            keys=tuple(self._pressed) if running else (),
        )

    def start(self) -> RolloverSnapshot:
        self._active = True
        self._paused = False
        self._waiting = len(self._pressed) > 0
        self._peak = 0
        return self.snapshot()

    def stop(self) -> RolloverSnapshot:
        self._active = False
        self._paused = False
        return self.snapshot()

    def down(self, key: str, repeat: bool = False) -> RolloverSnapshot:
        if key in self._targets and not repeat:
            self._pressed.add(key)
            if self._active and not self._paused and not self._waiting:
                self._peak = max(self._peak, len(self._pressed))
        return self.snapshot()

    def up(self, key: str) -> RolloverSnapshot:
        self._pressed.discard(key)
        if self._waiting and not self._pressed:
            self._waiting = False
        return self.snapshot()

    def blur(self) -> RolloverSnapshot:
        self._pressed.clear()
        self._waiting = False
        if self._active:
            self._paused = True
        return self.snapshot()

    def resume(self) -> RolloverSnapshot:
        if self._active:
            self._paused = False
            self._waiting = len(self._pressed) > 0
        return self.snapshot()

    def reset(self) -> RolloverSnapshot:
        self._peak = 0
        self._waiting = len(self._pressed) > 0
        return self.snapshot()

    def clear(self) -> RolloverSnapshot:
        """清空所有状态(含仍按住的键),用于「清空」按钮。"""
        self._pressed.clear()
        self._active = False
        self._paused = False
        self._waiting = False
        self._peak = 0
        return self.snapshot()


class ApmMeter:
    """最近 5 秒内的每分钟触发次数(APM)。"""

    def __init__(self, window_ms: float = APM_WINDOW_MS, keep_ms: float = 30000.0):
        self._window_ms = window_ms
        self._keep_ms = keep_ms
        self._times: Deque[float] = deque()

    def record(self, ts_ms: float) -> None:
        self._times.append(ts_ms)
        self._prune(ts_ms)

    def _prune(self, ts_ms: float) -> None:
        cutoff = ts_ms - self._keep_ms
        while self._times and self._times[0] < cutoff:
            self._times.popleft()

    def rate_at(self, ts_ms: float) -> int:
        self._prune(ts_ms)
        start = ts_ms - self._window_ms
        count = sum(1 for t in self._times if start < t <= ts_ms)
        return int(round(count * (60000.0 / self._window_ms)))

    def reset(self) -> None:
        self._times.clear()
