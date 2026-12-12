"""Guards against retaining the pre-provider generation adapter API."""

from __future__ import annotations

import importlib.util
import inspect

from genmaster.app import runs


def test_legacy_generation_adapter_module_is_removed() -> None:
    assert importlib.util.find_spec("genmaster.generation") is None


def test_app_run_workflows_do_not_accept_adapter_factories() -> None:
    from genmaster.app import samples

    workflows = [
        runs.execute_project_run,
        runs.execute_one_shot,
        samples.execute_sample_run,
        runs.execute_resume,
    ]

    for workflow in workflows:
        signature = inspect.signature(workflow)
        assert "adapter_factory" not in signature.parameters
