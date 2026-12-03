from __future__ import annotations

import time

from app.classify.pipeline import JobManager


def test_clear_history_keeps_running_and_removes_finished():
    manager = JobManager()
    done = manager.start("scan", "done", 1, lambda job: {"ok": 1})
    for _ in range(50):
        if done.status == "done":
            break
        time.sleep(0.01)
    assert done.status == "done"
    assert manager.get(done.id) is not None
    assert manager.clear_history() == 1
    assert manager.get(done.id) is None
