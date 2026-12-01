from app.services.rate_limit import RateLimiter


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def advance(self, seconds):
        self.t += seconds


def make(max_events=3, window=60):
    clock = Clock()
    return RateLimiter(max_events, window, clock=clock), clock


def test_allow_up_to_the_limit_then_blocks():
    rl, _ = make(3, 60)
    assert [rl.allow("a") for _ in range(3)] == [0, 0, 0]
    assert rl.allow("a") == 60


def test_wait_counts_down_and_blocked_attempts_are_not_counted():
    rl, clock = make(2, 60)
    rl.allow("a")
    clock.advance(10)
    rl.allow("a")
    assert rl.allow("a") == 50
    clock.advance(30)
    assert rl.allow("a") == 20
    clock.advance(20)  # the first event is now outside the window
    assert rl.allow("a") == 0


def test_window_expiry_frees_the_key():
    rl, clock = make(1, 60)
    assert rl.allow("a") == 0
    assert rl.allow("a") > 0
    clock.advance(61)
    assert rl.allow("a") == 0


def test_keys_are_independent():
    rl, _ = make(1, 60)
    assert rl.allow("a") == 0
    assert rl.allow("b") == 0
    assert rl.allow("a") > 0


def test_record_and_retry_after_for_failed_logins():
    rl, _ = make(3, 900)
    assert rl.retry_after("k") == 0
    rl.record("k")
    rl.record("k")
    assert rl.retry_after("k") == 0  # two failures: still allowed
    rl.record("k")
    assert rl.retry_after("k") == 900  # third failure blocks


def test_retry_after_does_not_record():
    rl, _ = make(1, 60)
    for _ in range(5):
        assert rl.retry_after("k") == 0
    assert rl.size() == 0


def test_reset_clears_the_key():
    rl, _ = make(1, 60)
    rl.record("k")
    assert rl.retry_after("k") > 0
    rl.reset("k")
    assert rl.retry_after("k") == 0
    rl.reset("never-seen")  # no error


def test_stale_keys_are_swept_so_memory_stays_bounded():
    rl, clock = make(5, 60)
    for i in range(400):
        rl.record("old-%d" % i)
    clock.advance(120)
    for i in range(200):  # enough calls to trigger the periodic sweep
        rl.record("new-%d" % i)
    assert rl.size() <= 200
