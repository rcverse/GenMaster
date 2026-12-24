"""Pydantic models for project, recipe, and sample-set configuration."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_serializer,
    model_validator,
)

from genmaster.errors import GenerationConfigError
from genmaster.types import ApiFormat, PromptMode, SchemaMode

SelectionMode = Literal["random_rows", "random_percent"]
DEFAULT_API_FORMAT: ApiFormat = "gemini"
DEFAULT_MODEL = "gemini-3.8-flash"
DEFAULT_TIMEOUT_SECONDS = 120
MAX_TIMEOUT_SECONDS = 86_400


class ProjectSection(BaseModel):
    """Top-level project metadata."""

    name: str
    created_at: Optional[str] = None
    source_file: str = "source.csv"
    default_recipe: Optional[str] = None
    recipe_field: Optional[str] = None
    default_sample_set: Optional[str] = None


class ProjectExportConfig(BaseModel):
    """Project-level export defaults."""

    source_columns: List[str] = Field(default_factory=list)
    generated_columns: List[str] = Field(default_factory=list)
    column_order: List[str] = Field(default_factory=list)
    display_names: Dict[str, str] = Field(default_factory=dict)


class LoggingConfig(BaseModel):
    """Project-level logging defaults."""

    console_level: str = "INFO"
    file_level: str = "DEBUG"
    file_path: str = "run.log"


class ProjectConfig(BaseModel):
    """Full project configuration stored in project.yaml."""

    project: ProjectSection
    export: ProjectExportConfig = Field(default_factory=ProjectExportConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)


class RecipeSection(BaseModel):
    """Top-level recipe metadata."""

    name: str
    created_at: Optional[str] = None


class RecipeInputConfig(BaseModel):
    """Recipe input-field selection."""

    selected_fields: List[str] = Field(default_factory=list)
    attachment_path_fields: List[str] = Field(default_factory=list)
    # A CSV column holding a JSON object of per-row provider extras. Hand-edited YAML
    # only; the frozen row cell is merged over generation.extra_body per job.
    provider_options_field: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def refuse_retired_attachment_key(cls, value: Any) -> Any:
        if isinstance(value, dict) and "attachment_path_field" in value:
            raise ValueError(
                "attachment_path_field requires repository conversion; "
                "current recipes use attachment_path_fields."
            )
        return value


class RecipePromptConfig(BaseModel):
    """Recipe prompt configuration."""

    mode: PromptMode
    system_prompt_file: Optional[str] = None
    user_suffix_file: Optional[str] = None
    prompt_file: Optional[str] = None

    @model_validator(mode="after")
    def _customized_has_no_suffix(self) -> RecipePromptConfig:
        if self.mode == "customized" and self.user_suffix_file is not None:
            raise ValueError("Customized mode uses a complete user template, not a user suffix.")
        return self


def validate_schema_mode(
    structured_output: bool, schema_mode: SchemaMode, strict_schema: bool,
) -> None:
    if schema_mode not in ("schema-in-request", "schema-in-prompt"):
        raise GenerationConfigError("schema_mode must be schema-in-request or schema-in-prompt.")
    if schema_mode == "schema-in-prompt":
        if not structured_output:
            raise GenerationConfigError(
                "schema-in-prompt requires structured output. Enable it with a schema file, "
                "or select schema-in-request."
            )
        if strict_schema:
            raise GenerationConfigError(
                "generation.strict_schema requires schema-in-request. Clear strict_schema, "
                "or select schema-in-request."
            )


class RecipeSchemaConfig(BaseModel):
    """Structured-output settings at the recipe level."""

    structured_output: bool = False
    schema_mode: SchemaMode = "schema-in-request"
    schema_file: Optional[str] = None


class RecipeGenerationConfig(BaseModel):
    """Generation settings that become frozen into a run."""

    api_format: ApiFormat = DEFAULT_API_FORMAT
    model: str = DEFAULT_MODEL
    base_url: Optional[str] = None
    api_key_env: Optional[str] = None
    max_output_tokens: Optional[int] = Field(default=None, ge=1)
    # Open strings, not closed enums: omission sends nothing, a literal "none" is a
    # value sent as "none", and no vendor-alias normalization happens. Each format
    # module documents its own suggestions (used by guided authoring).
    thinking_level: Optional[str] = None
    media_resolution: Optional[str] = None
    concurrency: int = Field(default=5, ge=1)
    retry_count: int = Field(default=3, ge=0)
    # How long GenMaster waits for each answer. Never sent to the provider.
    timeout_seconds: int = Field(
        default=DEFAULT_TIMEOUT_SECONDS, ge=1, le=MAX_TIMEOUT_SECONDS
    )
    strict_schema: bool = False
    extra_body: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("thinking_level", "media_resolution")
    @classmethod
    def _non_empty_when_set(cls, value: Optional[str], info: Any) -> Optional[str]:
        if value is not None and not value.strip():
            raise ValueError(
                f"generation.{info.field_name} must be a non-empty string; omit the "
                "field to use the model default."
            )
        return value

    @model_serializer(mode="wrap")
    def _omit_the_ordinary_timeout(self, handler: Any) -> Dict[str, Any]:
        # Saved previews and runs are identified by these values, and many were written
        # before the setting existed, so it is recorded only where it differs.
        values = handler(self)
        if values.get("timeout_seconds") == DEFAULT_TIMEOUT_SECONDS:
            del values["timeout_seconds"]
        return values


def resolve_authoring_model(
    api_format: ApiFormat,
    model: str | None,
    *,
    previous: RecipeGenerationConfig | None = None,
) -> str:
    """Resolve an omitted authoring model without carrying it across formats."""
    if model is not None:
        if not model.strip():
            raise ValueError("Choose a non-empty model with --model MODEL.")
        return model
    if previous is not None and previous.api_format == api_format:
        return previous.model
    if previous is None and api_format == DEFAULT_API_FORMAT:
        return DEFAULT_MODEL
    raise ValueError(f"Choose a model for api_format {api_format!r} with --model MODEL.")


class RecipeConfig(BaseModel):
    """Full recipe configuration stored in recipes/<name>/recipe.yaml."""

    model_config = ConfigDict(populate_by_name=True)

    recipe: RecipeSection
    input: RecipeInputConfig
    prompt: RecipePromptConfig
    schema_config: RecipeSchemaConfig = Field(
        default_factory=RecipeSchemaConfig,
        alias="schema",
        serialization_alias="schema",
    )
    generation: RecipeGenerationConfig = Field(default_factory=RecipeGenerationConfig)

    @model_validator(mode="after")
    def _schema_mode_rules(self) -> RecipeConfig:
        validate_schema_mode(
            self.schema_config.structured_output, self.schema_config.schema_mode,
            self.generation.strict_schema,
        )
        return self


class SampleSetManifest(BaseModel):
    """Durable sample-set metadata stored in sample_set.yaml."""

    name: str
    created_at: Optional[str] = None
    source_file: str
    source_file_hash: str
    selection_mode: SelectionMode
    requested_rows: Optional[int] = None
    requested_percent: Optional[float] = None
    seed: Optional[int] = None
    selected_row_count: int
    selected_row_indices: List[int] = Field(default_factory=list)
