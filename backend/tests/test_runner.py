"""Inline eval runner: one process per run."""

from __future__ import annotations

import pytest

from app.eval.runner import RunBusyError, run_lock


def test_second_process_on_the_same_run_is_refused(database):
    with run_lock(9001):
        with pytest.raises(RunBusyError), run_lock(9001):
            pass
        with run_lock(9002):  # other runs are not blocked
            pass


def test_lock_is_released_after_the_run(database):
    with run_lock(9003):
        pass
    with run_lock(9003):
        pass
