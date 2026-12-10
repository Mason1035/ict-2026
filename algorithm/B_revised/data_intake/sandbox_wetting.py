"""TEST_ONLY wetting indication for SANDBOX-01, with replayable capture timing."""
from dataclasses import dataclass, field
from enum import IntEnum

BASELINE_MS = 20_000
MIN_BASELINE_SAMPLES = 30
MAX_GAP_MS = 1_250
LED_DELTA = 20.0
BUZZER_DELTA = 50.0
CLEAR_DELTA = 8.0
LED_MS = 2_000
BUZZER_MS = 3_000
CLEAR_MS = 5_000


class State(IntEnum):
    NORMAL = 0
    LED = 1
    BUZZER = 2
    COLLECTING = 3
    UNAVAILABLE = 4


@dataclass
class Detector:
    state: State = State.COLLECTING
    first_ms: int | None = None
    last_ms: int | None = None
    ready: bool = False
    baseline: list[float] = field(default_factory=lambda: [0.0] * 3)
    samples: list[int] = field(default_factory=lambda: [0] * 3)
    led_since: list[int | None] = field(default_factory=lambda: [None] * 3)
    buzzer_since: list[int | None] = field(default_factory=lambda: [None] * 3)
    clear_since: int | None = None

    def _reset_timers(self) -> None:
        self.led_since[:] = [None] * 3
        self.buzzer_since[:] = [None] * 3
        self.clear_since = None

    def observe(self, time_ms: int, values: tuple[float | None, ...]) -> State:
        if len(values) != 3:
            raise ValueError("expected three soil channels")
        if self.last_ms is not None and time_ms <= self.last_ms:
            return self.state
        if self.last_ms is not None and time_ms - self.last_ms > MAX_GAP_MS:
            if not self.ready:
                self.first_ms = None
                self.baseline = [0.0] * 3
                self.samples = [0] * 3
            self.state = State.UNAVAILABLE if self.ready else State.COLLECTING
            self._reset_timers()

        if self.first_ms is None:
            self.first_ms = time_ms
        self.last_ms = time_ms
        if not self.ready:
            if time_ms - self.first_ms < BASELINE_MS:
                for channel, value in enumerate(values):
                    if value is not None:
                        self.baseline[channel] += value
                        self.samples[channel] += 1
                return self.state
            for channel, count in enumerate(self.samples):
                if count >= MIN_BASELINE_SAMPLES:
                    self.baseline[channel] /= count
            self.ready = True

        deltas = [
            value - self.baseline[channel]
            if value is not None and self.samples[channel] >= MIN_BASELINE_SAMPLES
            else None
            for channel, value in enumerate(values)
        ]
        if sum(delta is not None for delta in deltas) < 2:
            self._reset_timers()
            self.state = State.UNAVAILABLE
            return self.state
        led_votes = sum(delta is not None and delta >= LED_DELTA for delta in deltas)
        clear_votes = sum(delta is not None and delta < CLEAR_DELTA for delta in deltas)
        led_confirmed = self._confirmed(self.led_since, deltas, LED_DELTA, time_ms, LED_MS)
        buzzer_confirmed = self._confirmed(self.buzzer_since, deltas, BUZZER_DELTA, time_ms, BUZZER_MS)
        self.clear_since = self._since(self.clear_since, clear_votes >= 2 and led_votes < 2, time_ms)
        clear = self.clear_since is not None and time_ms - self.clear_since >= CLEAR_MS
        if buzzer_confirmed >= 2:
            self.state = State.BUZZER
        elif led_confirmed >= 2 and self.state != State.BUZZER:
            self.state = State.LED
        elif clear or self.state in (State.COLLECTING, State.UNAVAILABLE):
            self.state = State.NORMAL
        return self.state

    @staticmethod
    def _since(previous: int | None, present: bool, time_ms: int) -> int | None:
        if not present:
            return None
        return time_ms if previous is None else previous

    @classmethod
    def _confirmed(cls, since: list[int | None], deltas: list[float | None],
                   threshold: float, time_ms: int, duration_ms: int) -> int:
        confirmed = 0
        for channel, delta in enumerate(deltas):
            start = cls._since(since[channel], delta is not None and delta >= threshold, time_ms)
            since[channel] = start
            confirmed += start is not None and time_ms - start >= duration_ms
        return confirmed
