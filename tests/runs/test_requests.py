from pathlib import Path

import pytest

from genmaster.project.models import RecipeConfig
from genmaster.project.paths import atomic_write_yaml, read_yaml_file
from genmaster.runs.requests import build_provider_request, load_run_request_context
from genmaster.runs.state import load_job_manifest
from genmaster.runs.storage import RunPaths
from tests.runs.test_execute import (
    _create_attachment_project_and_run,
    _create_project_and_run,
    _write_text,
)


def _create_two_attachment_project_and_run(tmp_path: Path) -> tuple[Path, Path, Path]:
    from genmaster.project.service import RecipeUpsertRequest
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests._projects import create_project_with_recipe

    front = _write_text(tmp_path / "external/front.pdf", "%PDF-1.4 front")
    back = _write_text(tmp_path / "external/back.pdf", "%PDF-1.4 back")
    source_csv = _write_text(
        tmp_path / "external/source.csv",
        f"title,front,back\nAlpha,{front},{back}\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Analyze each file.")
    project_root = tmp_path / "demo-project"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title"],
            structured_output=False,
            attachment_path_fields=["front", "back"],
        ),
    )
    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143000",
            sample_set_name=None,
        )
    )
    return run_root, front, back


def _set_row_cell(run_root: Path, job_id: str, column: str, value: str) -> None:
    from tests.runs.storage_support import job, replace_frozen_job

    source_row_data = dict(job(run_root, job_id).source_row_data)
    source_row_data[column] = value
    replace_frozen_job(run_root, job_id, source_row_data=source_row_data)


def test_build_provider_request_preserves_system_instruction(tmp_path: Path) -> None:
    run_root = _create_project_and_run(tmp_path, structured_output=False)
    paths = RunPaths.for_root(run_root)
    config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))
    context = load_run_request_context(paths, config)

    request = build_provider_request(
        paths=paths,
        config=config,
        manifest=load_job_manifest(paths, "0001"),
        context=context,
        schema=None,
    )

    assert request.system_instruction == "Summarize each row."
    assert "<TITLE>" in request.request_text


def test_customized_request_renders_escaped_braces_and_selected_values(tmp_path: Path) -> None:
    from genmaster.runs.requests import build_request_text

    root = _create_project_and_run(tmp_path, structured_output=False)
    paths = RunPaths.for_root(root)
    config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))
    config.prompt.mode = "customized"
    job = load_job_manifest(paths, "0001")
    instruction, text = build_request_text(
        {"template": '  {{"code": 1}} {{unused}} {title} {title}\n'}, config, job,
    )
    assert instruction is None
    assert text == '  {"code": 1} {unused} Alpha Alpha\n'


def test_customized_rendering_refuses_unselected_conversion(tmp_path: Path) -> None:
    from genmaster.errors import PromptValidationError
    from genmaster.runs.requests import build_request_text

    root = _create_project_and_run(tmp_path, structured_output=False)
    paths = RunPaths.for_root(root)
    config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))
    config.prompt.mode = "customized"
    config.input.selected_fields = []
    with pytest.raises(PromptValidationError, match="literal braces"):
        build_request_text({"template": "{title!r}"}, config, load_job_manifest(paths, "0001"))


@pytest.mark.parametrize("attachments", [False, True])
@pytest.mark.parametrize("suffix", ["", "Literal {title} suffix."])
def test_zero_field_request_preserves_literal_instructions_suffix_and_files(
    tmp_path: Path, attachments: bool, suffix: str,
) -> None:
    root = (
        _create_attachment_project_and_run(tmp_path)
        if attachments else _create_project_and_run(tmp_path, structured_output=False)
    )
    paths = RunPaths.for_root(root)
    config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))
    config.input.selected_fields = []
    context = load_run_request_context(paths, config)
    context.prepared_prompt_assets["system_instruction"] = "Literal {{title}} {title}."
    context.prepared_prompt_assets["user_suffix"] = suffix
    request = build_provider_request(
        paths=paths, config=config, manifest=load_job_manifest(paths, "0001"),
        context=context, schema=None,
    )
    assert request.system_instruction == "Literal {{title}} {title}."
    expected = ["Analyze the attached file."] if attachments else []
    if suffix:
        expected.append(suffix)
    assert request.request_text == "\n\n".join(expected)
    assert len(request.file_parts) == int(attachments)


def test_build_provider_request_defaults_to_empty_extras(tmp_path: Path) -> None:
    run_root = _create_project_and_run(tmp_path, structured_output=False)
    paths = RunPaths.for_root(run_root)
    config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))

    request = build_provider_request(
        paths=paths,
        config=config,
        manifest=load_job_manifest(paths, "0001"),
        context=load_run_request_context(paths, config),
        schema=None,
    )

    assert request.extra_body == {}


def test_build_provider_request_copies_recipe_extras_for_each_job(tmp_path: Path) -> None:
    run_root = _create_project_and_run(tmp_path, structured_output=False)
    paths = RunPaths.for_root(run_root)
    config_payload = read_yaml_file(paths.config_file)
    config_payload["generation"]["api_format"] = "openai-chat"
    config_payload["generation"]["extra_body"] = {"vendor_option": {"mode": "balanced"}}
    atomic_write_yaml(paths.config_file, config_payload)
    config = RecipeConfig.model_validate(config_payload)
    context = load_run_request_context(paths, config)

    first = build_provider_request(
        paths=paths,
        config=config,
        manifest=load_job_manifest(paths, "0001"),
        context=context,
        schema=None,
    )
    second = build_provider_request(
        paths=paths,
        config=config,
        manifest=load_job_manifest(paths, "0002"),
        context=context,
        schema=None,
    )

    assert first.extra_body == {"vendor_option": {"mode": "balanced"}}
    assert second.extra_body == {"vendor_option": {"mode": "balanced"}}
    # Parallel workers must never share one mutable extras dictionary.
    assert first.extra_body is not second.extra_body
    first.extra_body["vendor_option"] = {"mode": "fast"}
    assert second.extra_body == {"vendor_option": {"mode": "balanced"}}
    assert config.generation.extra_body == {"vendor_option": {"mode": "balanced"}}


def test_build_provider_request_rejects_a_relative_attachment_path(tmp_path: Path) -> None:
    run_root = _create_attachment_project_and_run(tmp_path)
    paths = RunPaths.for_root(run_root)
    _set_row_cell(run_root, "0001", "attachment", "../escape.pdf")
    config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))
    context = load_run_request_context(paths, config)

    try:
        build_provider_request(
            paths=paths,
            config=config,
            manifest=load_job_manifest(paths, "0001"),
            context=context,
            schema=None,
        )
    except ValueError as error:
        assert "must be absolute" in str(error)
    else:
        raise AssertionError("expected attachment path validation error")


def test_a_blank_attachment_cell_produces_no_file_part(tmp_path: Path) -> None:
    """A blank cell means "no attachment for this row", not an error."""

    from genmaster.runs.requests import build_file_parts
    from genmaster.runs.state import load_job_manifest

    run_root = _create_attachment_project_and_run(tmp_path)
    paths = RunPaths.for_root(run_root)
    _set_row_cell(run_root, "0001", "attachment", "")
    config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))

    file_parts = build_file_parts(paths, config, load_job_manifest(paths, "0001"))

    assert file_parts == []
    config.input.selected_fields = ["id"]
    request = build_provider_request(
        paths=paths,
        config=config,
        manifest=load_job_manifest(paths, "0001"),
        context=load_run_request_context(paths, config),
        schema=None,
    )
    assert request.file_parts == []


def test_two_attachment_columns_produce_two_parts_in_column_order(tmp_path: Path) -> None:
    from genmaster.runs.requests import build_file_parts
    from genmaster.runs.state import load_job_manifest

    run_root, front, back = _create_two_attachment_project_and_run(tmp_path)
    paths = RunPaths.for_root(run_root)
    config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))

    file_parts = build_file_parts(paths, config, load_job_manifest(paths, "0001"))

    assert [part.path for part in file_parts] == [front, back]
    assert [part.display_name for part in file_parts] == ["front.pdf", "back.pdf"]
    assert all(part.sha256 for part in file_parts)


def test_a_blank_cell_in_one_attachment_column_skips_only_that_column(tmp_path: Path) -> None:
    from genmaster.runs.requests import build_file_parts
    from genmaster.runs.state import load_job_manifest

    run_root, _front, back = _create_two_attachment_project_and_run(tmp_path)
    _set_row_cell(run_root, "0001", "front", "")
    paths = RunPaths.for_root(run_root)
    config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))

    file_parts = build_file_parts(paths, config, load_job_manifest(paths, "0001"))

    assert [part.path for part in file_parts] == [back]


def test_a_missing_file_in_any_attachment_column_fails_the_row(tmp_path: Path) -> None:
    import pytest

    from genmaster.runs.requests import build_file_parts
    from genmaster.runs.state import load_job_manifest

    run_root, _front, _back = _create_two_attachment_project_and_run(tmp_path)
    _set_row_cell(run_root, "0001", "back", "/nonexistent/gone.pdf")
    paths = RunPaths.for_root(run_root)
    config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))

    with pytest.raises(ValueError, match="Attached source file is missing"):
        build_file_parts(paths, config, load_job_manifest(paths, "0001"))


def _two_template_request(tmp_path: Path):
    """Exercise frozen rendering independently of authoring admission."""
    from genmaster.runs.storage import RunStorage

    root = _create_project_and_run(tmp_path, structured_output=False)
    paths = RunPaths.for_root(root)
    store = RunStorage(root)
    config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))
    config.prompt.mode = 'customized'
    config.prompt.system_prompt_file = 'system_prompt.txt'
    config.prompt.user_suffix_file = None
    config.prompt.prompt_file = 'prompt.txt'
    assets = store.recipe_asset_dir('summary', 'prompts')
    (assets / 'system_prompt.txt').write_text('  Rule {body}. Literal {{title}}.\n')
    (assets / 'prompt.txt').write_text('  Read {title}.\n')
    atomic_write_yaml(paths.config_file, config.model_dump(mode='json', by_alias=True))
    context = load_run_request_context(paths, config)
    request = build_provider_request(paths=paths, config=config,
        manifest=load_job_manifest(paths, '0001'), context=context, schema=None)
    return root, request


def test_customized_frozen_request_renders_both_roles(tmp_path):
    _, request = _two_template_request(tmp_path)
    assert request.system_instruction == '  Rule First row. Literal {title}.\n'
    assert request.request_text == '  Read Alpha.\n'


def test_invalid_frozen_instruction_refuses_before_connector_factory(tmp_path):
    from genmaster.errors import PromptValidationError
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunStorage

    root, _ = _two_template_request(tmp_path)
    store = RunStorage(root)
    (store.recipe_asset_dir('summary', 'prompts') / 'system_prompt.txt').write_text('{body!r}')
    calls = []
    def forbidden(name):
        calls.append(name)
        raise AssertionError('connector factory must not be called')

    with pytest.raises(PromptValidationError, match='literal braces'):
        execute_run(root, forbidden)
    assert calls == []
    assert store.snapshot().attempts == {}


def test_later_recipe_invalid_instruction_preflights_all_groups(tmp_path):
    from genmaster.errors import PromptValidationError
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunStorage
    from tests.runs.test_execute import _create_multi_recipe_run

    root = _create_multi_recipe_run(tmp_path, recipe_cells=['detailed', ''])
    store = RunStorage(root)
    config_path = store.recipe_config_file('summary')
    config = read_yaml_file(config_path)
    config['prompt'] = {'mode': 'customized', 'prompt_file': 'prompt.txt',
                        'system_prompt_file': 'system_prompt.txt'}
    atomic_write_yaml(config_path, config)
    assets = store.recipe_asset_dir('summary', 'prompts')
    (assets / 'prompt.txt').write_text('Valid {title}.')
    (assets / 'system_prompt.txt').write_text('Invalid {title!r}.')
    built = []

    def forbidden(name):
        built.append(name)
        raise AssertionError('no recipe may reach its connector')

    with pytest.raises(PromptValidationError, match='literal braces'):
        execute_run(root, forbidden)
    assert built == []
    assert store.snapshot().attempts == {}
