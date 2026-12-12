"""Converted consumers use the same frozen rows, schemas, and selected answers."""

import json
from shutil import copytree

from genmaster.io import atomic_write_yaml, read_yaml_file
from genmaster.providers.models import ProviderResponse
from genmaster.runs.execute import execute_run
from genmaster.runs.export import write_export
from genmaster.runs.service import RunCreateRequest, create_run
from tests.cli.test_legacy_conversion import converter
from tests.cli.test_phase8_confirmation import invoke
from tests.cli.test_phase8_confirmation import prepared as prepared


def test_converted_multiple_recipes_keep_their_own_schema(prepared):
    workspace, project, _, _, _ = prepared
    (project / "inputs/source.csv").write_text("title,recipe\nAlpha,\nBeta,other\n")
    copytree(project / "recipes/summary", project / "recipes/other")
    config = read_yaml_file(project / "project.yaml")
    config["project"].update(recipe_field="recipe", default_recipe="summary")
    atomic_write_yaml(project / "project.yaml", config)
    for name, field in [("summary", "first"), ("other", "second")]:
        root = project / "recipes" / name
        raw = read_yaml_file(root / "recipe.yaml")
        raw["recipe"]["name"] = name
        raw["schema"] = {"structured_output": True, "schema_file": "schema.json"}
        atomic_write_yaml(root / "recipe.yaml", raw)
        (root / "schema.json").write_text(
            json.dumps(
                {"type": "object", "properties": {field: {"type": "string"}}, "required": [field]}
            )
        )
    root = create_run(RunCreateRequest(project, "summary", "production", "mixed", None))
    converter().convert(workspace, apply=True)

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            field = next(iter(prepared.request.schema["properties"]))
            return ProviderResponse(text=json.dumps({field: "answer-" + field}))

    execute_run(root, Connector())
    rows = [
        json.loads(line) for line in write_export(root, format="jsonl").read_text().splitlines()
    ]
    assert rows[0]["first"] == "answer-first"
    assert rows[1]["second"] == "answer-second"


def test_converted_sample_comparison_has_the_same_workbook_values(prepared, monkeypatch):
    from openpyxl import load_workbook

    from genmaster.app import runs, samples

    workspace, project, _, _, _ = prepared
    copytree(project / "recipes/summary", project / "recipes/other")
    raw = read_yaml_file(project / "recipes/other/recipe.yaml")
    raw["recipe"]["name"] = "other"
    atomic_write_yaml(project / "recipes/other/recipe.yaml", raw)
    monkeypatch.setattr(samples, "_prepare_run_execution", runs._prepare_run_execution)
    invoke(workspace, "sample-set", "create", "demo", "trial", "--rows", "1")
    result, records = invoke(
        workspace,
        "sample",
        "run",
        "demo",
        "--sample-set",
        "trial",
        "--recipe",
        "summary",
        "--recipe",
        "other",
        "--yes",
    )
    assert result.exit_code == 0, result.stdout
    members = records[-1]["data"]["runs"]
    before_path = records[-1]["data"]["comparison_path"]
    before_sheet = load_workbook(before_path).active
    assert before_sheet is not None
    before = list(before_sheet.values)
    converter().convert(workspace, apply=True)
    args = ["sample", "compare", "demo"]
    for member in members:
        args.extend(["--run", member["run_name"]])
    compared, output = invoke(workspace, *args)
    assert compared.exit_code == 0, compared.stdout
    after_sheet = load_workbook(output[-1]["data"]["workbook_path"]).active
    assert after_sheet is not None
    after = list(after_sheet.values)
    assert after == before
