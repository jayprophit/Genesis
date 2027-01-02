"""Bounded, analysis-only orchestration for independent Genesis backend calls."""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable, Sequence

from .agent import Backend


_TASK_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")


@dataclass(frozen=True)
class TeamTask:
    """A named analysis task, with no tool or execution capabilities."""

    name: str
    text: str

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not _TASK_NAME.fullmatch(self.name):
            raise ValueError(
                "task name must be 1-128 characters and contain only "
                "letters, digits, '.', '_' or '-' (starting with a letter or digit)"
            )
        if not isinstance(self.text, str) or not self.text.strip():
            raise ValueError("task text must be a non-blank string")


@dataclass(frozen=True)
class TeamTaskResult:
    """The text response for one named task."""

    name: str
    output: str


class AnalysisTeam:
    """Run bounded analysis-only backend calls concurrently.

    Each task gets a fresh backend from ``backend_factory`` and an empty tool
    list. This API provides no tool executor, filesystem/network interface,
    nested-team facility, or file-writing operation to its workers.
    """

    def __init__(
        self,
        backend_factory: Callable[[], Backend],
        *,
        max_workers: int = 4,
    ) -> None:
        if not callable(backend_factory):
            raise TypeError("backend_factory must be callable")
        if isinstance(max_workers, bool) or not isinstance(max_workers, int) or max_workers < 1:
            raise ValueError("max_workers must be a positive integer")
        self._backend_factory = backend_factory
        self.max_workers = max_workers

    def run(self, tasks: Sequence[TeamTask]) -> list[TeamTaskResult]:
        """Analyze a finite list/tuple of named tasks and preserve its order."""
        if not isinstance(tasks, (list, tuple)):
            raise TypeError("tasks must be an explicit finite list or tuple of TeamTask values")

        task_list = tuple(tasks)
        if any(not isinstance(task, TeamTask) for task in task_list):
            raise TypeError("every task must be a TeamTask")
        names = [task.name for task in task_list]
        if len(set(names)) != len(names):
            raise ValueError("task names must be unique")
        if not task_list:
            return []

        worker_count = min(self.max_workers, len(task_list))
        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            futures = [executor.submit(self._analyze, task) for task in task_list]
            # Reading futures in submission order makes result order deterministic;
            # future.result() re-raises the original worker exception.
            return [
                TeamTaskResult(name=task.name, output=future.result())
                for task, future in zip(task_list, futures)
            ]

    def _analyze(self, task: TeamTask) -> str:
        backend = self._backend_factory()
        if not callable(getattr(backend, "generate", None)):
            raise TypeError("backend_factory must return a Genesis Backend")
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a bounded analysis-only worker. Analyze the task and "
                    "report findings; do not execute tools, access external resources, "
                    "spawn workers, or modify files."
                ),
            },
            {"role": "user", "content": task.text},
        ]
        return backend.generate(messages, [])
