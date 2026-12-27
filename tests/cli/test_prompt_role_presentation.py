"""All previews show filenames and actual sent fields per prompt role."""

import json
from pathlib import Path

import pytest

from tests.cli.test_customized_instructions import create, flags, invoke, plan


@pytest.mark.parametrize('mode', ['default', 'customized'])
@pytest.mark.parametrize('kind', ['start', 'sample', 'one-shot', 'resume'])
def test_prompt_roles_across_all_preview_kinds(tmp_path, mode, kind):
    from typer.testing import CliRunner

    from genmaster.cli.app import app
    from genmaster.runs.service import RunCreateRequest, create_run

    root, source, instructions, user = create(tmp_path)
    if mode == 'default':
        changed = invoke(tmp_path, 'recipe', 'update', 'demo', 'two', '--prompt-mode', mode,
            '--prompt-instructions', str(instructions), '--prompt-user', str(user))
        assert changed.exit_code == 0, changed.output
    if kind == 'one-shot':
        authored = flags(instructions, user)
        authored[authored.index('customized')] = mode
        args = ['run', 'one-shot', '--data', str(source), '--recipe-name', 'two', *authored]
    elif kind == 'resume':
        create_run(RunCreateRequest(root, 'two', 'production', 'frozen', None))
        (root / 'recipes/two/system_prompt.txt').write_text('Edited {unused}.')
        args = ['run', 'resume', 'demo', 'frozen']
    elif kind == 'sample':
        made = invoke(tmp_path, 'sample-set', 'create', 'demo', 'trial', '--rows', '1')
        assert made.exit_code == 0, made.output
        args = ['sample', 'run', 'demo', '--sample-set', 'trial', '--recipe', 'two']
    else:
        args = ['run', 'start', 'demo', '--recipe', 'two']
    forecast = plan(invoke(tmp_path, *args, '--dry-run'))
    if kind == 'one-shot':
        roles = forecast['prompt_roles']
    elif kind == 'resume':
        roles = forecast['prompt_roles']['two']
    else:
        roles = forecast['recipes'][0]['prompt_roles']
    expected = {
        'schema_block': None,
        'instructions': {'file': 'instructions.txt' if kind == 'one-shot' else 'system_prompt.txt',
                         'fields': ['policy', 'title'] if mode == 'customized' else []},
        'user': {'file': 'user.txt' if kind == 'one-shot' else (
                     'prompt.txt' if mode == 'customized' else 'user_suffix.txt'),
                 'fields': ['title'] if mode == 'customized' else ['unused', 'title', 'policy']}}
    assert roles == expected
    saved = json.loads(Path(forecast['plan_path']).read_text())
    assert 'prompt_roles' in json.dumps(saved['forecast'])
    human = CliRunner().invoke(app, ['--workspace', str(tmp_path / 'genmaster'),
                                     *args, '--dry-run'], env={'COLUMNS': '200', 'TERM': 'dumb'})
    assert human.exit_code == 0, human.output
    text = ' '.join(human.stdout.split())
    instructions_file, user_file = expected['instructions']['file'], expected['user']['file']
    sent = list(dict.fromkeys(expected['instructions']['fields'] + expected['user']['fields']))
    assert f"Sends columns {', '.join(sent)}" in text
    if mode == 'customized':
        assert f'Prompt user prompt {user_file} with title' in text
        assert f'system prompt {instructions_file} with policy, title' in text
    else:
        assert f'Prompt {instructions_file}' in text
        assert f'then suffix {user_file}' in text


@pytest.mark.parametrize('kind', ['start', 'resume'])
def test_a_shown_request_names_each_prompt_part_and_its_own_columns(tmp_path, kind):
    from typer.testing import CliRunner

    from genmaster.cli.app import app
    from genmaster.runs.service import RunCreateRequest, create_run

    root, _, _, _ = create(tmp_path)
    args = ['run', 'start', 'demo', '--recipe', 'two']
    if kind == 'resume':
        create_run(RunCreateRequest(root, 'two', 'production', 'frozen', None))
        args = ['run', 'resume', 'demo', 'frozen']
    shown = CliRunner().invoke(
        app, ['--workspace', str(tmp_path / 'genmaster'), *args, '--dry-run', '--show-row', '1'],
        env={'COLUMNS': '200', 'TERM': 'dumb'})
    assert shown.exit_code == 0, shown.output
    request = [' '.join(line.split()) for line in shown.stdout.split('▶ Request')[1].splitlines()]
    assert 'System prompt · from policy, title' in request
    assert 'User prompt · from title' in request


def test_a_recipe_folder_copied_by_hand_still_shows_its_request(tmp_path):
    import shutil

    from typer.testing import CliRunner

    from genmaster.cli.app import app

    root, _, _, _ = create(tmp_path)
    shutil.copytree(root / 'recipes/two', root / 'recipes/copy')  # its recipe.yaml still says two
    args = ['run', 'start', 'demo', '--recipe', 'copy', '--dry-run', '--show-row', '1']
    shown = CliRunner().invoke(app, ['--workspace', str(tmp_path / 'genmaster'), *args],
                               env={'COLUMNS': '200', 'TERM': 'dumb'})
    assert shown.exit_code == 0, shown.output
    assert 'User prompt · from title' in ' '.join(shown.stdout.split())
    [request] = plan(invoke(tmp_path, *args))['shown_requests']
    assert set(request) == {
        'row', 'source_row', 'row_count', 'recipe_name', 'instructions', 'message',
        'message_columns', 'files', 'schema', 'schema_mode', 'blank_columns', 'columns_not_sent',
        'row_options', 'problem', 'source_row_data'}


def test_user_only_and_default_without_suffix_have_explicit_role_shape(tmp_path):
    root, source, _, user = create(tmp_path)
    forecast = plan(invoke(tmp_path, 'run', 'one-shot', '--data', str(source),
        '--recipe-name', 'solo', '--prompt-mode', 'customized', '--prompt-user', str(user),
        '--field', 'title', '--api-key-env', 'GEMINI_API_KEY', '--dry-run'))
    assert forecast['prompt_roles'] == {'schema_block': None, 'instructions': None,
        'user': {'file': 'user.txt', 'fields': ['title']}}
    default = plan(invoke(tmp_path, 'run', 'start', 'demo', '--recipe', 'summary', '--dry-run'))
    assert default['recipes'][0]['prompt_roles'] == {
        'schema_block': None,
        'instructions': {'file': 'system_prompt.txt', 'fields': []},
        'user': {'file': None, 'fields': ['title']}}


@pytest.mark.parametrize('kind', ['start', 'sample', 'one-shot', 'resume'])
def test_applied_preview_recovers_frozen_role_details_without_sources(tmp_path, monkeypatch, kind):
    import shutil

    from genmaster.app import runs, samples
    from genmaster.providers.models import ProviderResponse
    from genmaster.runs.service import RunCreateRequest, create_run

    root, source, instructions, user = create(tmp_path)
    calls = []

    class Connector:
        api_format = 'gemini'

        def generate(self, prepared):
            calls.append(prepared.request)
            return ProviderResponse(text='done')

    monkeypatch.setenv('GEMINI_API_KEY', 'dummy-local-only')
    monkeypatch.setattr(runs, '_prepare_run_execution', lambda *a, **kw: lambda name: Connector())
    monkeypatch.setattr(samples, '_prepare_run_execution', runs._prepare_run_execution)
    if kind == 'one-shot':
        args = ['run', 'one-shot', '--data', str(source), '--recipe-name', 'two',
                *flags(instructions, user)]
    elif kind == 'sample':
        made = invoke(tmp_path, 'sample-set', 'create', 'demo', 'trial', '--rows', '1')
        assert made.exit_code == 0, made.output
        args = ['sample', 'run', 'demo', '--sample-set', 'trial', '--recipe', 'two']
    elif kind == 'resume':
        create_run(RunCreateRequest(root, 'two', 'production', 'frozen', None))
        args = ['run', 'resume', 'demo', 'frozen']
    else:
        args = ['run', 'start', 'demo', '--recipe', 'two']
    forecast = plan(invoke(tmp_path, *args, '--dry-run'))
    applied = invoke(tmp_path, 'run', 'apply', '--id', forecast['plan_id'], '--yes')
    assert applied.exit_code == 0, applied.output
    assert len(calls) == 1
    for path in [source, instructions, user]:
        path.unlink()
    shutil.rmtree(root / 'recipes')
    recovered = plan(invoke(tmp_path, 'run', 'apply', '--id', forecast['plan_id']))
    if kind == 'one-shot':
        roles = recovered['prompt_roles']
    elif kind == 'resume':
        roles = recovered['prompt_roles']['two']
    else:
        roles = recovered['recipes'][0]['prompt_roles']
    assert roles == {'schema_block': None,
                     'instructions': {'file': 'system_prompt.txt', 'fields': ['policy', 'title']},
                     'user': {'file': 'prompt.txt', 'fields': ['title']}}
    assert len(calls) == 1
