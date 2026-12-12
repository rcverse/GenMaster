import pytest


def test_app_call_does_not_relabel_programmer_errors(tmp_path) -> None:
    from genmaster.cli.commands._shared import CommandOutput, app_call
    from genmaster.cli.context import InvocationContext, OutputFormat

    output = CommandOutput(
        InvocationContext(tmp_path / "genmaster", OutputFormat.HUMAN, False),
        "project.list",
    )

    with pytest.raises(RuntimeError, match="programmer bug"):
        app_call(output, lambda: (_ for _ in ()).throw(RuntimeError("programmer bug")))


def test_console_entrypoint_has_one_unexpected_error_boundary(monkeypatch, capsys) -> None:
    from genmaster.cli import app as cli_app

    monkeypatch.setattr(
        cli_app,
        "app",
        lambda: (_ for _ in ()).throw(RuntimeError("programmer bug")),
    )

    with pytest.raises(SystemExit) as raised:
        cli_app.main()

    assert raised.value.code == 1
    assert "Unexpected error: programmer bug" in capsys.readouterr().err


def test_console_entrypoint_does_not_catch_successful_typer_exit(monkeypatch) -> None:
    from genmaster.cli import app as cli_app

    monkeypatch.setattr(cli_app, "app", lambda: (_ for _ in ()).throw(SystemExit(0)))

    with pytest.raises(SystemExit) as raised:
        cli_app.main()

    assert raised.value.code == 0
