"""Two customised assets: admission, consent and sent-field disclosure."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from genmaster.cli.app import app
from genmaster.project.service import load_recipe_config
from tests.cli.test_authoring_contract import _project


def invoke(tmp_path, *args):
    return CliRunner().invoke(app, ['--workspace', str(tmp_path / 'genmaster'),
        '--output', 'jsonl', '--no-input', *args])


def assets(tmp_path):
    root = _project(tmp_path)
    source = tmp_path / 'external/source.csv'
    source.write_text('title,policy,unused\nAlpha,Concise,PRIVATE\n')
    (root / 'inputs/source.csv').write_text(source.read_text())
    instructions = tmp_path / 'instructions.txt'
    instructions.write_text('  Follow {policy}. Literal {{unused}}. {title}\n')
    user = tmp_path / 'user.txt'
    user.write_text('  Read {title}.\n')
    return root, source, instructions, user


def flags(instructions, user):
    return ['--prompt-mode', 'customized', '--prompt-user', str(user),
            '--prompt-instructions', str(instructions), '--field', 'unused',
            '--field', 'title', '--field', 'policy',
            '--api-key-env', 'GEMINI_API_KEY']


def create(tmp_path):
    root, source, instructions, user = assets(tmp_path)
    result = invoke(tmp_path, 'recipe', 'create', 'demo', 'two', *flags(instructions, user))
    assert result.exit_code == 0, result.output
    return root, source, instructions, user


def plan(result):
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout.splitlines()[0])['data']


def test_customized_roles_replace_preserve_duplicate_and_clear(tmp_path):
    root, _, instructions, user = create(tmp_path)
    recipe = root / 'recipes/two'
    config = load_recipe_config(root, 'two')
    assert config.prompt.system_prompt_file == 'system_prompt.txt'
    assert config.prompt.prompt_file == 'prompt.txt'
    assert config.prompt.user_suffix_file is None
    instructions.write_text('Changed {policy}.')
    assert (recipe / 'system_prompt.txt').read_text().startswith('  Follow')
    for role, path in [('instructions', instructions), ('user', user)]:
        path.write_text('Replacement {policy}.' if role == 'instructions' else 'User {title}.')
        result = invoke(tmp_path, 'recipe', 'update', 'demo', 'two', '--prompt-' + role, str(path))
        assert result.exit_code == 0, result.output
    result = invoke(tmp_path, 'recipe', 'update', 'demo', 'two', '--model', 'other-model')
    assert result.exit_code == 0, result.output
    result = invoke(tmp_path, 'recipe', 'duplicate', 'demo', 'two', 'copy')
    assert result.exit_code == 0, result.output
    for name in ['prompt.txt', 'system_prompt.txt']:
        assert (root / 'recipes/copy' / name).read_bytes() == (recipe / name).read_bytes()
    result = invoke(tmp_path, 'recipe', 'update', 'demo', 'two', '--clear-prompt-instructions')
    assert result.exit_code == 0, result.output
    assert load_recipe_config(root, 'two').prompt.system_prompt_file is None
    assert not (recipe / 'system_prompt.txt').exists()
    assert (recipe / 'prompt.txt').read_text() == 'User {title}.'
    assert (root / 'recipes/copy/system_prompt.txt').read_text() == 'Replacement {policy}.'


@pytest.mark.parametrize('kind', ['start', 'sample', 'one-shot', 'resume'])
def test_all_preview_kinds_disclose_instruction_only_fields(tmp_path, kind):
    from genmaster.runs.service import RunCreateRequest, create_run

    root, source, instructions, user = create(tmp_path)
    if kind == 'start':
        args = ['run', 'start', 'demo', '--recipe', 'two']
    elif kind == 'sample':
        made = invoke(tmp_path, 'sample-set', 'create', 'demo', 'trial', '--rows', '1')
        assert made.exit_code == 0, made.output
        args = ['sample', 'run', 'demo', '--sample-set', 'trial', '--recipe', 'two']
    elif kind == 'resume':
        create_run(RunCreateRequest(root, 'two', 'production', 'frozen', None))
        (root / 'recipes/two/system_prompt.txt').write_text('Edited {unused}.')
        args = ['run', 'resume', 'demo', 'frozen']
    else:
        args = ['run', 'one-shot', '--data', str(source), '--recipe-name', 'two',
                *flags(instructions, user)]
    forecast = plan(invoke(tmp_path, *args, '--dry-run'))
    sent = forecast['selected_fields'] if kind in ['one-shot', 'resume'] else (
        forecast['recipes'][0]['selected_fields'])
    assert sent == ({'two': ['policy', 'title']} if kind == 'resume' else ['policy', 'title'])
    if kind == 'one-shot':
        saved = json.loads(Path(forecast['plan_path']).read_text())
        assert saved['arguments']['definition']['selected_fields'] == ['unused', 'title', 'policy']
        assert saved['arguments']['definition']['prompt_paths'] == [str(user), str(instructions)]
    assert load_recipe_config(root, 'two').input.selected_fields == ['unused', 'title', 'policy']


@pytest.mark.parametrize('bad', ['Bad {policy!r}.', 'Bad {"json": 1}.', 'Bad {missing}.'])
def test_instruction_grammar_refuses_without_saving(tmp_path, bad):
    root, _, instructions, user = assets(tmp_path)
    instructions.write_text(bad)
    result = invoke(tmp_path, 'recipe', 'create', 'demo', 'bad', *flags(instructions, user))
    assert result.exit_code == 1, result.output
    assert ('literal braces' in result.stdout or 'not selected' in result.stdout)
    assert not (root / 'recipes/bad').exists()


def test_unreadable_second_asset_and_set_clear_preserve_recipe(tmp_path):
    root, _, instructions, _ = create(tmp_path)
    recipe = root / 'recipes/two'
    before = {p.name: p.read_bytes() for p in recipe.iterdir()}
    instructions.write_bytes(b'\xff')
    result = invoke(tmp_path, 'recipe', 'update', 'demo', 'two',
                    '--prompt-instructions', str(instructions))
    assert result.exit_code == 1, result.output
    assert before == {p.name: p.read_bytes() for p in recipe.iterdir()}
    instructions.write_text('Valid {policy}.')
    result = invoke(tmp_path, 'recipe', 'update', 'demo', 'two',
        '--prompt-instructions', str(instructions), '--clear-prompt-instructions')
    assert result.exit_code == 1, result.output
    assert 'set and clear' in result.stdout
    assert before == {p.name: p.read_bytes() for p in recipe.iterdir()}
    result = invoke(tmp_path, 'recipe', 'update', 'demo', 'summary', '--clear-prompt-instructions')
    assert result.exit_code == 1


def test_two_file_method_switch_prunes_destination_assets(tmp_path):
    root, _, instructions, user = create(tmp_path)
    result = invoke(tmp_path, 'recipe', 'update', 'demo', 'two', '--prompt-mode', 'default')
    assert result.exit_code == 1
    instructions.write_text('Literal {policy}.')
    result = invoke(tmp_path, 'recipe', 'update', 'demo', 'two', '--prompt-mode', 'default',
                    '--prompt-instructions', str(instructions))
    assert result.exit_code == 0, result.output
    assert not (root / 'recipes/two/prompt.txt').exists()
    result = invoke(tmp_path, 'recipe', 'update', 'demo', 'two', '--prompt-mode', 'customized',
                    '--prompt-user', str(user))
    assert result.exit_code == 0, result.output
    assert not (root / 'recipes/two/system_prompt.txt').exists()


@pytest.mark.parametrize('asset_name', ['instructions', 'user'])
def test_both_one_shot_assets_bind_consent_and_replay(tmp_path, monkeypatch, asset_name):
    from genmaster.app import runs
    from genmaster.providers.models import ProviderResponse
    from genmaster.runs.storage import RunStorage

    _, source, instructions, user = assets(tmp_path)
    calls = []

    class Connector:
        api_format = 'gemini'

        def generate(self, prepared):
            calls.append(prepared.request)
            return ProviderResponse(text='done')

    monkeypatch.setenv('GEMINI_API_KEY', 'dummy-stub-only')
    monkeypatch.setattr(runs, '_prepare_run_execution', lambda *a, **k: lambda name: Connector())
    forecast = plan(invoke(tmp_path, 'run', 'one-shot', '--data', str(source),
        '--recipe-name', 'two', *flags(instructions, user), '--dry-run'))
    asset = instructions if asset_name == 'instructions' else user
    original = asset.read_text()
    asset.write_text(original + 'drift')
    refused = invoke(tmp_path, 'run', 'apply', '--id', forecast['plan_id'], '--yes')
    assert refused.exit_code == 1, refused.output
    assert not calls
    asset.write_text(original)
    result = invoke(tmp_path, 'run', 'apply', '--id', forecast['plan_id'], '--yes')
    assert result.exit_code == 0, result.output
    run = json.loads(result.stdout.splitlines()[-1])['data']['run']
    assert len(calls) == 1
    assert calls[0].system_instruction == '  Follow Concise. Literal {unused}. Alpha\n'
    assert calls[0].request_text == '  Read Alpha.\n'
    snapshot = RunStorage(Path(run['run_path'])).snapshot()
    request = next(iter(snapshot.attempts.values())).request
    assert request is not None
    assert request['system_instruction'] == calls[0].system_instruction
    assert request['request_text'] == calls[0].request_text
    source.unlink()
    instructions.unlink()
    user.unlink()
    result = invoke(tmp_path, 'run', 'apply', '--id', forecast['plan_id'])
    assert result.exit_code == 0, result.output
    assert len(calls) == 1


def test_duplicate_revalidates_both_templates_before_copy(tmp_path):
    root, _, _, _ = create(tmp_path)
    (root / 'recipes/two/system_prompt.txt').write_text('Invalid {policy!r}.')
    result = invoke(tmp_path, 'recipe', 'duplicate', 'demo', 'two', 'invalid-copy')
    assert result.exit_code == 1, result.output
    assert 'literal braces' in result.stdout
    assert not (root / 'recipes/invalid-copy').exists()


def test_freezing_keeps_both_roles_after_recipe_edits(tmp_path):
    from genmaster.runs.requests import build_provider_request, load_run_request_context
    from genmaster.runs.service import RunCreateRequest, create_run
    from genmaster.runs.state import load_job_manifest, load_run_recipe_configs
    from genmaster.runs.storage import RunPaths

    root, _, _, _ = create(tmp_path)
    run = create_run(RunCreateRequest(root, 'two', 'production', 'frozen', None))
    recipe = root / 'recipes/two'
    (recipe / 'system_prompt.txt').write_text('Edited instruction {unused}.')
    (recipe / 'prompt.txt').write_text('Edited user {unused}.')
    paths = RunPaths.for_root(run)
    config = load_run_recipe_configs(paths)['two']
    request = build_provider_request(paths=paths, config=config,
        manifest=load_job_manifest(paths, '0001'), context=load_run_request_context(paths, config),
        schema=None)
    assert request.system_instruction == '  Follow Concise. Literal {unused}. Alpha\n'
    assert request.request_text == '  Read Alpha.\n'


def test_per_row_recipe_uses_its_own_instruction_arrangement(tmp_path, monkeypatch):
    from genmaster.app import runs
    from genmaster.providers.models import ProviderResponse

    root, _, _, _ = create(tmp_path)
    (root / 'inputs/source.csv').write_text(
        'title,policy,unused,recipe\nAlpha,Concise,PRIVATE,other\nBeta,Detailed,PRIVATE,\n')
    changed = invoke(tmp_path, 'project', 'update', 'demo', '--recipe-field', 'recipe')
    assert changed.exit_code == 0, changed.output
    other = tmp_path / 'other.txt'
    other.write_text('Other {title}.')
    made = invoke(tmp_path, 'recipe', 'create', 'demo', 'other', '--prompt-mode', 'customized',
        '--prompt-user', str(other), '--field', 'title',
        '--api-key-env', 'GEMINI_API_KEY')
    assert made.exit_code == 0, made.output
    calls = []

    class Connector:
        api_format = 'gemini'

        def generate(self, prepared):
            value = prepared.request
            calls.append((value.job_id, value.system_instruction, value.request_text))
            return ProviderResponse(text='done')

    monkeypatch.setenv('GEMINI_API_KEY', 'dummy-local-only')
    monkeypatch.setattr(runs, '_prepare_run_execution', lambda *a, **k: lambda name: Connector())
    forecast = plan(invoke(tmp_path, 'run', 'start', 'demo', '--recipe', 'two', '--dry-run'))
    fields = {r['recipe_name']: r['selected_fields'] for r in forecast['recipes']}
    assert fields == {'two': ['policy', 'title'], 'other': ['title']}
    sent = invoke(tmp_path, 'run', 'apply', '--id', forecast['plan_id'], '--yes')
    assert sent.exit_code == 0, sent.output
    assert sorted(calls) == [
        ('0001', None, 'Other Alpha.'),
        ('0002', '  Follow Detailed. Literal {unused}. Beta\n', '  Read Beta.\n')]


def test_guided_user_replacement_preserves_existing_instruction_asset(tmp_path, monkeypatch):
    from genmaster.app import recipes
    from genmaster.cli.guided import recipe as guided
    from tests.cli.test_authoring_contract import _context

    root, _, _, user = create(tmp_path)
    view = recipes.show_recipe(tmp_path / 'genmaster', 'demo', 'two')
    form = recipes.RecipeFormContext('demo', ['title', 'policy', 'unused'], [], view)
    assert guided._existing_prompt_paths(view) == [root / 'recipes/two/prompt.txt',
                                                  root / 'recipes/two/system_prompt.txt']
    monkeypatch.setattr(guided, '_selected_recipe_fields', lambda fields: {'prompt_user'})
    monkeypatch.setattr(guided.interaction, 'select_prompt_file', lambda *a, **kw: user)
    monkeypatch.setattr(guided.interaction, 'select_one', lambda *a, **kw: 'replace')
    request, _ = guided._recipe_section_request(_context(tmp_path), form, 'prompt')
    result = recipes.update_recipe(request)
    assert result.config.prompt.system_prompt_file == 'system_prompt.txt'
    assert (root / 'recipes/two/system_prompt.txt').read_text().startswith('  Follow')


def test_customized_authored_suffix_is_refused(tmp_path):
    from pydantic import ValidationError

    from genmaster.project.models import RecipePromptConfig

    with pytest.raises(ValidationError, match='complete user template'):
        RecipePromptConfig(mode='customized', prompt_file='prompt.txt',
                           user_suffix_file='suffix.txt')
