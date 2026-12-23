import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from argon2 import PasswordHasher

from stoa_keep.core.passwords import hash_password, verify_password


@pytest.mark.parametrize(
    ("method", "use_password"),
    [
        ("hash", lambda: hash_password("correct-horse-battery")),
        ("verify", lambda: verify_password("stored-hash", "correct-horse-battery")),
    ],
)
def test_passwords_are_hashed_one_at_a_time_to_save_memory(monkeypatch, method, use_password):
    running = []
    running_counts = []

    def slow_hashing(*_arguments: object) -> bool:
        running.append(method)
        running_counts.append(len(running))
        time.sleep(0.02)
        running.pop()
        return True

    monkeypatch.setattr(PasswordHasher, method, slow_hashing)
    with ThreadPoolExecutor(5) as people:
        for attempt in [people.submit(use_password) for _ in range(5)]:
            attempt.result()
    assert running_counts == [1] * 5
