"""Guided file selection changes only the requested role and saves only after review."""

import pytest

from genmaster.app import recipes
from genmaster.cli.guided import recipe as guided
from tests.cli.test_authoring_contract import _context
from tests.cli.test_customized_instructions import create


def existing_form(tmp_path):
    root, _, instructions, user = create(tmp_path)
    view = recipes.show_recipe(tmp_path / 'genmaster', 'demo', 'two')
    return root, recipes.RecipeFormContext('demo', ['title', 'policy', 'unused'], [], view), (
        instructions, user)


@pytest.mark.parametrize('role', ['prompt_instructions', 'prompt_user'])
@pytest.mark.parametrize('action', ['keep', 'replace', 'clear'])
def test_guided_section_independent_role_actions(tmp_path, monkeypatch, role, action):
    root, form, assets = existing_form(tmp_path)
    offered = []
    monkeypatch.setattr(guided, '_selected_recipe_fields', lambda fields: {role})

    def choose(label, choices, **kwargs):
        offered.extend(choice.value for choice in choices)
        return action if action != 'clear' or role == 'prompt_instructions' else 'keep'

    monkeypatch.setattr(guided.interaction, 'select_one', choose)
    replacement = tmp_path / 'replacement.txt'
    replacement.write_text('Replacement {title}.')
    monkeypatch.setattr(guided.interaction, 'select_prompt_file', lambda *a, **kw: replacement)
    request, changes = guided._recipe_section_request(_context(tmp_path), form, 'prompt')
    assert set(offered) == ({'keep', 'replace', 'clear'} if role == 'prompt_instructions'
                            else {'keep', 'replace'})
    if action == 'keep' or action == 'clear' and role == 'prompt_user':
        assert changes == {}
        return
    saved = recipes.update_recipe(request)
    if role == 'prompt_instructions':
        assert (root / 'recipes/two/prompt.txt').read_text() == assets[1].read_text()
        assert saved.config.prompt.system_prompt_file == (
            None if action == 'clear' else 'system_prompt.txt')
    else:
        assert (root / 'recipes/two/system_prompt.txt').read_text() == assets[0].read_text()
        assert (root / 'recipes/two/prompt.txt').read_text() == replacement.read_text()


def test_guided_customized_create_collects_both_roles_and_reviews(tmp_path, monkeypatch, capsys):
    root, form, (instructions, user) = existing_form(tmp_path)
    form = recipes.RecipeFormContext('demo', form.source_headers, [], None)
    chosen = []
    monkeypatch.setattr(guided.interaction, 'select_one',
        lambda label, choices, **kw: (
            'customized' if label == 'Prompt mode' else kw.get('default', '')))

    def confirm(label, **kw):
        return label in ['Add system prompt file?', 'Save this recipe?']

    monkeypatch.setattr(guided.interaction, 'confirm', confirm)
    monkeypatch.setattr(guided.interaction, 'select_prompt_file',
        lambda label, **kw: chosen.append(label) or (
            instructions if label == 'System prompt file' else user))
    monkeypatch.setattr(guided.interaction, 'choose_csv_fields',
                        lambda *a, **kw: ['title', 'policy'])
    monkeypatch.setattr(guided.interaction, 'select_many', lambda *a, **kw: [])
    monkeypatch.setattr(guided.interaction, 'input_text',
                        lambda label, **kw: kw.get('default', ''))
    request = guided.collect_recipe_request(_context(tmp_path), 'demo', 'guided', form=form)
    assert request is not None
    assert chosen == ['User prompt file', 'System prompt file']
    assert request.definition.prompt_paths == [user, instructions]
    text = capsys.readouterr().out
    assert 'Columns in system prompt' in text and 'policy' in text
    assert 'System prompt file' in text and 'instructions.txt' in text
    recipes.create_recipe(request)
    assert (root / 'recipes/guided/system_prompt.txt').read_text() == instructions.read_text()


def test_guided_clear_cancellation_preserves_both_assets(tmp_path, monkeypatch):
    root, form, _ = existing_form(tmp_path)
    before = {p.name: p.read_bytes() for p in (root / 'recipes/two').iterdir()}
    monkeypatch.setattr(guided.recipes, 'load_recipe_form_context', lambda *a: form)
    monkeypatch.setattr(guided, '_selected_recipe_fields', lambda fields: {'prompt_instructions'})
    monkeypatch.setattr(guided.interaction, 'select_one',
        lambda label, choices, **kw: 'prompt' if label == 'Section' else 'clear')
    confirmations = []
    monkeypatch.setattr(guided.interaction, 'confirm',
        lambda label, **kw: confirmations.append(label) or False)
    guided.configure_recipe(_context(tmp_path), 'demo', 'two')
    assert 'Save recipe changes?' in confirmations
    assert before == {p.name: p.read_bytes() for p in (root / 'recipes/two').iterdir()}


def test_guided_change_review_names_role_fields_before_cancel(tmp_path, monkeypatch, capsys):
    root, form, _ = existing_form(tmp_path)
    replacement = tmp_path / 'replacement.txt'
    replacement.write_text('New rule {unused}.')
    monkeypatch.setattr(guided.recipes, 'load_recipe_form_context', lambda *a: form)
    monkeypatch.setattr(guided, '_selected_recipe_fields', lambda fields: {'prompt_instructions'})
    monkeypatch.setattr(guided.interaction, 'select_one',
        lambda label, choices, **kw: 'prompt' if label == 'Section' else 'replace')
    monkeypatch.setattr(guided.interaction, 'select_prompt_file', lambda *a, **kw: replacement)
    monkeypatch.setattr(guided.interaction, 'confirm', lambda *a, **kw: False)
    guided.configure_recipe(_context(tmp_path), 'demo', 'two')
    text = capsys.readouterr().out
    assert 'System prompt file' in text and 'replacement.txt' in text
    assert 'Columns in system prompt' in text and 'unused' in text
    assert 'Columns in user prompt' in text and 'title' in text
    assert (root / 'recipes/two/system_prompt.txt').read_text().startswith('  Follow')


@pytest.mark.parametrize('save', [False, True])
def test_setup_shared_form_admits_two_templates_only_after_review(tmp_path, monkeypatch, save):
    from genmaster.cli.guided import setup

    _, _, (instructions, user) = existing_form(tmp_path)
    source = tmp_path / 'external/source.csv'
    monkeypatch.setattr(guided.interaction, 'input_text',
        lambda label, **kw: 'onboard' if label == 'Project name' else 'guided')
    monkeypatch.setattr(guided.interaction, 'select_one',
        lambda label, choices, **kw: 'table' if label == 'Source type' else (
            'customized' if label == 'Prompt mode' else kw.get('default', '')))
    monkeypatch.setattr(guided.interaction, 'select_table_file', lambda *a, **kw: source)
    monkeypatch.setattr(guided.interaction, 'select_prompt_file', lambda label, **kw: (
        instructions if label == 'System prompt file' else user))
    monkeypatch.setattr(guided.interaction, 'choose_csv_fields',
                        lambda *a, **kw: ['title', 'policy'])
    monkeypatch.setattr(guided.interaction, 'select_many', lambda *a, **kw: [])
    monkeypatch.setattr(guided.interaction, 'confirm', lambda label, **kw: (
        save if label == 'Save this recipe?' else label in [
            'Create the first recipe now?', 'Add system prompt file?']))
    setup.run_setup(_context(tmp_path))
    root = tmp_path / 'genmaster/projects/onboard'
    assert root.is_dir()
    assert (root / 'recipes/guided').exists() is save
    if save:
        config = recipes.show_recipe(tmp_path / 'genmaster', 'onboard', 'guided').config
        assert config.prompt.system_prompt_file == 'system_prompt.txt'
        assert config.prompt.prompt_file == 'prompt.txt'
    assert not (root / '.env').exists()


@pytest.mark.parametrize('mode', ['default', 'customized'])
def test_guided_method_switch_collects_destination_roles(tmp_path, monkeypatch, mode):
    from tests.cli.test_customized_instructions import invoke

    _, form, (instructions, user) = existing_form(tmp_path)
    if mode == 'customized':
        result = invoke(tmp_path, 'recipe', 'update', 'demo', 'two', '--prompt-mode', 'default',
            '--prompt-instructions', str(instructions), '--prompt-user', str(user))
        assert result.exit_code == 0, result.output
        view = recipes.show_recipe(tmp_path / 'genmaster', 'demo', 'two')
        form = recipes.RecipeFormContext('demo', form.source_headers, [], view)
    labels = []
    monkeypatch.setattr(guided, '_selected_recipe_fields', lambda fields: {'prompt_mode'})
    monkeypatch.setattr(guided.interaction, 'select_one', lambda *a, **kw: mode)
    monkeypatch.setattr(guided.interaction, 'confirm', lambda *a, **kw: True)
    monkeypatch.setattr(guided.interaction, 'select_prompt_file', lambda label, **kw: (
        labels.append(label) or (instructions if label.lower().endswith('prompt file')
                                 and 'User' not in label else user)))
    request, changes = guided._recipe_section_request(_context(tmp_path), form, 'prompt')
    assert labels == (['Prompt file', 'User suffix file'] if mode == 'default' else
                      ['User prompt file', 'System prompt file'])
    expected_paths = [instructions, user] if mode == 'default' else [user, instructions]
    assert request.prompt_paths == expected_paths
    assert ('Prompt file' if mode == 'default' else 'System prompt file') in changes
    assert ('User suffix file' if mode == 'default' else 'User prompt file') in changes
    saved = recipes.update_recipe(request)
    assert saved.config.prompt.mode == mode


@pytest.mark.parametrize('role,clear_allowed', [
    ('prompt_instructions', False), ('prompt_user', True)])
def test_default_guided_required_instructions_and_optional_suffix(tmp_path, monkeypatch,
                                                                role, clear_allowed):
    from tests.cli.test_customized_instructions import invoke

    root, _, (instructions, user) = existing_form(tmp_path)
    changed = invoke(tmp_path, 'recipe', 'update', 'demo', 'two', '--prompt-mode', 'default',
                     '--prompt-instructions', str(instructions), '--prompt-user', str(user))
    assert changed.exit_code == 0, changed.output
    view = recipes.show_recipe(tmp_path / 'genmaster', 'demo', 'two')
    form = recipes.RecipeFormContext('demo', ['title', 'policy', 'unused'], [], view)
    offered = []
    monkeypatch.setattr(guided, '_selected_recipe_fields', lambda fields: {role})

    def choose(label, choices, **kw):
        offered.extend(choice.value for choice in choices)
        return 'clear' if clear_allowed else 'keep'

    monkeypatch.setattr(guided.interaction, 'select_one', choose)
    request, changes = guided._recipe_section_request(_context(tmp_path), form, 'prompt')
    assert ('clear' in offered) is clear_allowed
    if clear_allowed:
        saved = recipes.update_recipe(request)
        assert saved.config.prompt.user_suffix_file is None
        assert not (root / 'recipes/two/user_suffix.txt').exists()
        assert (root / 'recipes/two/system_prompt.txt').read_text() == instructions.read_text()
    else:
        assert changes == {}
