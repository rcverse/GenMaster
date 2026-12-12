from pathlib import Path


def test_invocation_context_resolves_workspace_and_jsonl_input_policy(tmp_path: Path) -> None:
    from genmaster.cli.context import InvocationContext, OutputFormat

    context = InvocationContext.build(
        cwd=tmp_path,
        workspace=None,
        output=OutputFormat.JSONL,
        no_input=False,
    )

    assert context.workspace_root == tmp_path / "genmaster"
    assert context.output is OutputFormat.JSONL
    assert context.no_input is True
