"""TEST_ONLY wetting indication for SANDBOX-01, with replayable capture timing."""
from dataclasses import dataclass, field
from enum import IntEnum

BASELINE_MS = 20_000
MIN_BASELINE_SAMPLES = 30
MAX_GAP_MS = 1_250
LED_DELTA = 15.0
BUZZER_DELTA = 55.0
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
    since: list[int | None] = field(default_factory=lambda: [None] * 3)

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
            self.since = [None] * 3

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
            for channel, value in enumerate(values)
            if value is not None and self.samples[channel] >= MIN_BASELINE_SAMPLES
        ]
        if len(deltas) < 2:
            self.since = [None] * 3
            self.state = State.UNAVAILABLE
            return self.state

        led_votes = sum(delta >= LED_DELTA for delta in deltas)
        buzzer_votes = sum(delta >= BUZZER_DELTA for delta in deltas)
        clear_votes = sum(delta < CLEAR_DELTA for delta in deltas)
        conditions = (led_votes >= 2, buzzer_votes >= 2, clear_votes >= 2 and led_votes < 2)
        durations = (LED_MS, BUZZER_MS, CLEAR_MS)
        reached = []
        for index, (present, duration) in enumerate(zip(conditions, durations)):
            if not present:
                self.since[index] = None
            elif self.since[index] is None:
                self.since[index] = time_ms
            reached.append(
                self.since[index] is not None and time_ms - self.since[index] >= duration
            )
        led, buzzer, clear = reached
        if buzzer:
            self.state = State.BUZZER
        elif led and self.state != State.BUZZER:
            self.state = State.LED
        elif clear or self.state in (State.COLLECTING, State.UNAVAILABLE):
            self.state = State.NORMAL
        return self.state
