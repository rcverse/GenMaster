"""A second `run apply` that arrives while the first is still making its run."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from genmaster.app import plans
from genmaster.runs import service
from tests.e2e import fake_provider
from tests.e2e.operator_cli import Operator


def _one_shot(operator: Operator) -> str:
    return operator.preview(
        "run", "one-shot", "--data", operator.root / "demo.csv", "--recipe-name", "screen",
        "--prompt-mode", "default", "--prompt-instructions", operator.write("ask.txt", "Ask."),
        "--field", "title", "--api-format", "openai-chat", "--model", "stub-model",
        "--base-url", operator.base_url, "--api-key-env", "TEST_KEY")


def _start(operator: Operator) -> str:
    return operator.preview("run", "start", "demo")


def _sample(operator: Operator) -> str:
    assert operator.cli("sample-set", "create", "demo", "both", "--rows", 2).exit_code == 0
    return operator.preview("sample", "run", "demo", "--sample-set", "both")


@pytest.mark.parametrize("preview", [_start, _one_shot, _sample])
def test_an_apply_that_arrives_while_the_run_is_being_made_waits_for_it(
    operator: Operator, monkeypatch: pytest.MonkeyPatch, preview
) -> None:
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title").exit_code == 0
    plan_id = preview(operator)
    seen: list[object] = []

    def second() -> None:
        try:
            seen.append(plans.load_application(operator.workspace, plan_id)[1])
        except Exception as exc:
            seen.append(exc)

    make_run = service._create_run
    late: list[threading.Thread] = []

    def slow(request: service.RunCreateRequest) -> Path:
        # The preview is recorded as applied by now, and its run is not on disk yet.
        if not late:
            late.append(threading.Thread(target=second))
            late[0].start()
            time.sleep(0.3)
        return make_run(request)

    monkeypatch.setattr(service, "_create_run", slow)
    applied = operator.cli("run", "apply", "--id", plan_id, "--yes")
    late[0].join(timeout=15)

    assert applied.exit_code == 0, applied.output
    assert seen == [True]
    assert len(fake_provider.CALLS) == 2
