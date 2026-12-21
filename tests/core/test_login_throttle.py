from datetime import UTC, datetime, timedelta

from stoa_keep.core.login_throttle import LoginThrottle

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)


def test_locks_after_max_failures_and_unlocks_after_window():
    throttle = LoginThrottle(max_failures=5, window=timedelta(minutes=15))
    for minute in range(5):
        assert not throttle.is_locked("1.2.3.4", now=NOW + timedelta(minutes=minute))
        throttle.record_failure("1.2.3.4", now=NOW + timedelta(minutes=minute))

    assert throttle.is_locked("1.2.3.4", now=NOW + timedelta(minutes=5))
    assert not throttle.is_locked("5.6.7.8", now=NOW + timedelta(minutes=5))
    # Lần sai đầu tiên hết hiệu lực sau 15 phút, còn 4 lần nên mở khóa
    assert not throttle.is_locked("1.2.3.4", now=NOW + timedelta(minutes=15))


def test_reset_clears_failures():
    throttle = LoginThrottle(max_failures=2)
    throttle.record_failure("1.2.3.4", now=NOW)
    throttle.record_failure("1.2.3.4", now=NOW)
    throttle.reset("1.2.3.4")
    assert not throttle.is_locked("1.2.3.4", now=NOW)
