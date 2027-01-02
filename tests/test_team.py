import threading
import time

import pytest

from genesis_model.team import AnalysisTeam, TeamTask


class RecordingBackend:
    def __init__(self, response, tools_seen):
        self.response = response
        self.tools_seen = tools_seen

    def generate(self, messages, tools):
        self.tools_seen.append((messages, tools))
        return self.response


def test_team_returns_results_in_caller_task_order_and_passes_no_tools():
    tools_seen = []

    class DelayedBackend(RecordingBackend):
        def generate(self, messages, tools):
            time.sleep({"first": 0.03, "second": 0.01, "third": 0}[messages[-1]["content"]])
            return super().generate(messages, tools)

    team = AnalysisTeam(
        lambda: DelayedBackend("analysis", tools_seen),
        max_workers=3,
    )
    tasks = [
        TeamTask("first", "first"),
        TeamTask("second", "second"),
        TeamTask("third", "third"),
    ]

    results = team.run(tasks)

    assert [(result.name, result.output) for result in results] == [
        ("first", "analysis"),
        ("second", "analysis"),
        ("third", "analysis"),
    ]
    assert len(tools_seen) == 3
    assert all(tools == [] for _, tools in tools_seen)


def test_team_respects_worker_limit_and_never_exceeds_task_count():
    lock = threading.Lock()
    active = 0
    peak = 0

    class CountingBackend:
        def generate(self, messages, tools):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
            time.sleep(0.02)
            with lock:
                active -= 1
            return messages[-1]["content"]

    tasks = [TeamTask(f"task-{index}", str(index)) for index in range(6)]
    results = AnalysisTeam(CountingBackend, max_workers=2).run(tasks)
    assert peak == 2
    assert peak <= 2
    assert [result.output for result in results] == [str(index) for index in range(6)]

    peak = 0
    AnalysisTeam(CountingBackend, max_workers=8).run([TeamTask("only", "one")])
    assert peak == 1


def test_team_returns_empty_for_no_tasks():
    assert AnalysisTeam(lambda: None).run([]) == []


@pytest.mark.parametrize(
    "name",
    ["", " ", " leading", "trailing ", "has space", "../path", "a" * 129, None],
)
def test_team_rejects_invalid_task_names(name):
    with pytest.raises(ValueError):
        TeamTask(name, "analyze")


@pytest.mark.parametrize("text", ["", " ", "\n\t", None])
def test_team_rejects_blank_or_non_string_task_text(text):
    with pytest.raises(ValueError):
        TeamTask("valid", text)


def test_team_rejects_duplicate_names_and_non_explicit_or_invalid_task_lists():
    team = AnalysisTeam(lambda: None)
    task = TeamTask("duplicate", "analyze")
    with pytest.raises(ValueError, match="unique"):
        team.run([task, TeamTask("duplicate", "another task")])
    with pytest.raises(TypeError, match="finite"):
        team.run(iter([task]))
    with pytest.raises(TypeError, match="TeamTask"):
        team.run([{"name": "not-a-task", "text": "analyze"}])


@pytest.mark.parametrize("max_workers", [0, -1, True, 1.5])
def test_team_rejects_invalid_worker_bounds(max_workers):
    with pytest.raises(ValueError, match="positive integer"):
        AnalysisTeam(lambda: None, max_workers=max_workers)


def test_team_propagates_worker_exceptions():
    failure = RuntimeError("backend failed")

    class FailingBackend:
        def generate(self, messages, tools):
            raise failure

    with pytest.raises(RuntimeError, match="backend failed") as raised:
        AnalysisTeam(FailingBackend).run([TeamTask("task", "analyze")])
    assert raised.value is failure
