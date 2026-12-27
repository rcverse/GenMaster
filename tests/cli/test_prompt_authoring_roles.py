"""Role-named authoring, current spelling and explicit mode changes."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from genmaster.cli.commands.recipe import recipe_app
from genmaster.cli.commands.run import run_app
from genmaster.project.service import load_recipe_config
from tests.cli.test_authoring_contract import _context, _project, _write_file
from tests.cli.test_phase8_confirmation import prepared as prepared


def invoke(tmp_path, *args):
    return CliRunner().invoke(recipe_app, list(args), obj=_context(tmp_path))


def assets(tmp_path):
    root = _project(tmp_path)
    instructions = _write_file(tmp_path / 'instructions.txt', 'Literal {title} instructions.')
    user = _write_file(tmp_path / 'user.txt', 'Read {title}.')
    return root, instructions, user


@pytest.mark.parametrize('mode', ['default', 'customized'])
def test_role_named_create_persists_roles_and_duplicate(tmp_path, mode):
    root, instructions, user = assets(tmp_path)
    flags = ['--prompt-user', str(user)]
    if mode == 'default':
        flags += ['--prompt-instructions', str(instructions)]
    result = invoke(tmp_path, 'create', 'demo', 'roles', '--prompt-mode', mode,
                    '--field', 'title', '--api-key-env', 'GEMINI_API_KEY', *flags)
    assert result.exit_code == 0, result.output
    config = load_recipe_config(root, 'roles')
    assert config.prompt.mode == mode
    assert config.prompt.system_prompt_file == ('system_prompt.txt' if mode == 'default' else None)
    assert config.prompt.user_suffix_file == ('user_suffix.txt' if mode == 'default' else None)
    assert config.prompt.prompt_file == ('prompt.txt' if mode == 'customized' else None)
    copied = invoke(tmp_path, 'duplicate', 'demo', 'roles', 'copy')
    assert copied.exit_code == 0, copied.output
    assert load_recipe_config(root, 'copy').prompt == config.prompt


def test_default_updates_preserve_the_other_role_and_clear_suffix(tmp_path):
    root, instructions, user = assets(tmp_path)
    result = invoke(tmp_path, 'update', 'demo', 'summary', '--prompt-user', str(user))
    assert result.exit_code == 0, result.output
    result = invoke(tmp_path, 'update', 'demo', 'summary',
                    '--prompt-instructions', str(instructions))
    assert result.exit_code == 0, result.output
    recipe = root / 'recipes/summary'
    assert (recipe / 'user_suffix.txt').read_text() == user.read_text()
    assert (recipe / 'system_prompt.txt').read_text() == instructions.read_text()
    result = invoke(tmp_path, 'update', 'demo', 'summary', '--model', 'other-model')
    assert result.exit_code == 0, result.output
    assert load_recipe_config(root, 'summary').prompt.user_suffix_file == 'user_suffix.txt'
    result = invoke(tmp_path, 'update', 'demo', 'summary', '--clear-prompt-user')
    assert result.exit_code == 0, result.output
    assert load_recipe_config(root, 'summary').prompt.user_suffix_file is None
    assert not (recipe / 'user_suffix.txt').exists()
    assert (recipe / 'system_prompt.txt').read_text() == instructions.read_text()


@pytest.mark.parametrize('flags, message', [
    (['--prompt-mode', 'customized'], '--prompt-user'),
    (['--prompt-user', 'USER', '--clear-prompt-user'], 'set and clear'),
])
def test_refused_update_preserves_files(tmp_path, flags, message):
    root, _, user = assets(tmp_path)
    flags = [str(user) if value == 'USER' else value for value in flags]
    before = {p: p.read_bytes() for p in (root / 'recipes/summary').iterdir()}
    result = invoke(tmp_path, 'update', 'demo', 'summary', *flags)
    assert result.exit_code == 1, result.output
    assert message in result.stdout
    assert before == {p: p.read_bytes() for p in before}


def test_explicit_mode_switch_and_customized_update(tmp_path):
    root, instructions, user = assets(tmp_path)
    result = invoke(tmp_path, 'update', 'demo', 'summary', '--prompt-mode', 'customized',
                    '--prompt-user', str(user))
    assert result.exit_code == 0, result.output
    recipe = root / 'recipes/summary'
    assert not (recipe / 'system_prompt.txt').exists()
    assert (recipe / 'prompt.txt').read_text() == user.read_text()
    user.write_text('Changed {title}.')
    result = invoke(tmp_path, 'update', 'demo', 'summary', '--prompt-user', str(user))
    assert result.exit_code == 0, result.output
    assert (recipe / 'prompt.txt').read_text() == 'Changed {title}.'
    result = invoke(tmp_path, 'update', 'demo', 'summary', '--model', 'other-model')
    assert result.exit_code == 0, result.output
    assert load_recipe_config(root, 'summary').prompt.mode == 'customized'
    result = invoke(tmp_path, 'update', 'demo', 'summary', '--clear-prompt-user')
    assert result.exit_code == 1
    result = invoke(tmp_path, 'update', 'demo', 'summary', '--prompt-mode', 'default')
    assert result.exit_code == 1
    result = invoke(tmp_path, 'update', 'demo', 'summary', '--prompt-mode', 'default',
                    '--prompt-instructions', str(instructions))
    assert result.exit_code == 0, result.output
    assert load_recipe_config(root, 'summary').prompt.user_suffix_file is None
    assert not (recipe / 'prompt.txt').exists()


@pytest.mark.parametrize('mode,flags,message', [
    ('default', ['--prompt-user', 'USER'], '--prompt-instructions'),
    ('customized', ['--prompt-instructions', 'INSTRUCTIONS'], '--prompt-user'),
    ('simple', ['--prompt-instructions', 'INSTRUCTIONS'], 'Unsupported prompt mode'),
])
def test_role_requirements_and_old_spelling_refused(tmp_path, mode, flags, message):
    root, instructions, user = assets(tmp_path)
    flags = [str(user) if x == 'USER' else str(instructions) if x == 'INSTRUCTIONS' else x
             for x in flags]
    result = invoke(tmp_path, 'create', 'demo', 'invalid', '--prompt-mode', mode, *flags)
    assert result.exit_code == 1, result.output
    assert message.lower() in result.stdout.lower()
    assert not (root / 'recipes/invalid').exists()


@pytest.mark.parametrize('app,command', [(recipe_app, 'create'), (recipe_app, 'update'),
                                       (run_app, 'one-shot')])
def test_help_exposes_roles_and_refuses_old_flag(tmp_path, app, command):
    from genmaster.cli.app import app as root_app

    group = 'run' if command == 'one-shot' else 'recipe'
    help_result = CliRunner().invoke(root_app, [group, command, '--help'])
    assert help_result.exit_code == 0
    assert '--prompt-instructions' in help_result.stdout
    assert '--prompt-user' in help_result.stdout
    assert '--prompt-path' not in help_result.stdout
    args = [command, 'demo', 'summary'] if command != 'one-shot' else [command]
    result = CliRunner().invoke(app, [*args, '--prompt-path', 'old.txt'], obj=_context(tmp_path))
    assert result.exit_code == 2


@pytest.mark.parametrize('mode', ['default', 'customized'])
def test_role_named_one_shot_preview_saves_canonical_arguments(tmp_path, mode):
    _, instructions, user = assets(tmp_path)
    flags = ['--prompt-user', str(user)]
    if mode == 'default':
        flags += ['--prompt-instructions', str(instructions)]
    result = CliRunner().invoke(run_app,
        ['one-shot', '--data', str(tmp_path / 'external/source.csv'),
        '--recipe-name', 'roles', '--prompt-mode', mode, '--field', 'title',
        '--api-key-env', 'GEMINI_API_KEY', *flags, '--dry-run'],
        obj=_context(tmp_path))
    assert result.exit_code == 0, result.output
    plan = json.loads(result.stdout.splitlines()[0])['data']
    assert plan['prompt_mode'] == mode
    saved = json.loads(Path(plan['plan_path']).read_text())
    assert saved['arguments']['definition']['prompt_mode'] == mode
    assert saved['arguments']['definition']['prompt_paths'] == ([str(instructions), str(user)]
                                                  if mode == 'default' else [str(user)])


@pytest.mark.usefixtures("any_file_will_do")
def test_guided_create_uses_default_choice(tmp_path, monkeypatch):
    from tests.cli.test_guided_format_first import _collect

    request, calls = _collect(tmp_path, monkeypatch, 'gemini')
    assert request is not None
    assert request.definition.prompt_mode == 'default'
    choices = dict(calls['select_one'])['Prompt mode']
    assert choices == [('default', 'Default'), ('customized', 'Customized')]


@pytest.mark.parametrize('mode', ['default', 'customized'])
def test_role_named_preview_apply_and_replay_without_sources(prepared, mode):
    from tests.cli.test_phase8_confirmation import invoke as root_invoke
    from tests.cli.test_phase8_confirmation import preview

    workspace, _, source, instructions, calls = prepared
    user = source.parent / 'user-template.txt'
    user.write_text('Read {title}.')
    args = ['run', 'one-shot', '--data', str(source), '--recipe-name', 'roles',
            '--prompt-mode', mode, '--field', 'title', '--prompt-user', str(user),
            '--api-key-env', 'GEMINI_API_KEY']
    if mode == 'default':
        args += ['--prompt-instructions', str(instructions)]
    plan = preview(workspace, args)
    applied, records = root_invoke(workspace, 'run', 'apply', '--id', plan['plan_id'], '--yes')
    assert applied.exit_code == 0, applied.output
    run_path = records[-1]['data']['run']['run_path']
    assert len(calls) == 2
    source.unlink()
    instructions.unlink()
    user.unlink()
    replayed, records = root_invoke(workspace, 'run', 'apply', '--id', plan['plan_id'])
    assert replayed.exit_code == 0, replayed.output
    assert records[-1]['data']['run']['run_path'] == run_path
    assert records[-1]['data']['run']['request_reused'] is True
    assert len(calls) == 2


def test_guided_mode_switch_collects_destination_template(tmp_path, monkeypatch):
    from genmaster.app import recipes
    from genmaster.cli.guided import recipe as guided

    root, _, user = assets(tmp_path)
    view = recipes.show_recipe(tmp_path / 'genmaster', 'demo', 'summary')
    form = recipes.RecipeFormContext('demo', ['title'], [], view)
    monkeypatch.setattr(guided, '_selected_recipe_fields', lambda fields: {'prompt_mode'})
    monkeypatch.setattr(guided.interaction, 'select_one', lambda *a, **k: 'customized')
    monkeypatch.setattr(guided.interaction, 'confirm', lambda *a, **k: False)
    labels = []
    monkeypatch.setattr(guided.interaction, 'select_prompt_file',
                        lambda label, **kw: labels.append(label) or user)
    request, _ = guided._recipe_section_request(_context(tmp_path), form, 'prompt')
    assert labels == ['User prompt file']
    assert request.prompt_paths == [user]
    recipes.update_recipe(request)
    assert load_recipe_config(root, 'summary').prompt.mode == 'customized'
