"""Pin the provider SDK surface GenMaster depends on.

``pyproject.toml`` pins ``google-genai==3.9.0`` and leaves ``openai>=3.19.2``
open-ended upward, so a silent OpenAI SDK upgrade can rename methods or drop
model fields without any unit test noticing. These tests introspect the installed
packages only — no network, no credentials — so CI fails loudly here instead of
in production.

Every assertion mirrors a real call site or attribute read in
``src/genmaster/providers/gemini.py``, ``openai.py``, ``openai_compatible.py``, and
``src/genmaster/runs/batch.py``.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable


def _accepts(func: Callable, *param_names: str) -> None:
    """Assert an SDK method accepts every keyword GenMaster passes to it.

    A parameter is accepted when it is named explicitly or absorbed by a
    ``**kwargs`` (VAR_KEYWORD) catch-all.
    """

    signature = inspect.signature(func)
    params = signature.parameters
    has_kwargs = any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values())
    missing = [name for name in param_names if name not in params and not has_kwargs]
    assert not missing, (
        f"{func.__qualname__} no longer accepts keyword(s) {missing}; "
        f"signature is now {signature}"
    )


# --- google-genai: Files API -------------------------------------------------


def test_gemini_files_api_surface() -> None:
    from google.genai.files import Files

    # generate() and prepare_batch(): client.files.upload(file=..., config=...)
    _accepts(Files.upload, "file", "config")
    # generate() cleanup and cleanup_batch_inputs(): client.files.delete(name=...)
    _accepts(Files.delete, "name")
    # download_batch_results(): client.files.download(file=...)
    _accepts(Files.download, "file")


def test_gemini_uploaded_file_fields() -> None:
    from google.genai import types

    # _tracked_upload() reads .name (always) and .uri (attachments).
    assert "name" in types.File.model_fields
    assert "uri" in types.File.model_fields


# --- google-genai: Interactions API ------------------------------------------


def test_gemini_interactions_create_surface() -> None:
    from google.genai._gaos.google_genai import GeminiNextGenInteractions

    # generate() passes model=, input=, store=, system_instruction=,
    # generation_config=, response_format=. The SDK routes these through a
    # **body catch-all, so what must not change is that catch-all's existence.
    signature = inspect.signature(GeminiNextGenInteractions.create)
    assert any(
        p.kind is inspect.Parameter.VAR_KEYWORD for p in signature.parameters.values()
    ), f"Interactions.create lost its **body passthrough: {signature}"


def test_gemini_interaction_response_fields() -> None:
    from google.genai._gaos.google_genai import interactions

    # generate() reads .status, .output_text, .id, .errors off the response.
    for field in ("status", "output_text", "id", "errors"):
        assert field in interactions.Interaction.model_fields


def test_gemini_extra_body_rule_keys_match_the_installed_interactions_types() -> None:
    """The runtime wrapper is **body, so ownership lists pin the typed request bodies."""

    from google.genai._gaos.types.interactions.createagentinteraction import (
        CreateAgentInteraction,
    )
    from google.genai._gaos.types.interactions.createmodelinteraction import (
        CreateModelInteraction,
    )
    from google.genai._gaos.types.interactions.generationconfig import GenerationConfig
    from google.genai._gaos.types.interactions.textresponseformat import (
        TextResponseFormat,
    )

    from genmaster.providers.gemini import (
        FALSE_ONLY_EXTRA_BODY_KEYS,
        GENERATION_CONFIG_REJECTED_KEYS,
        LEGACY_RESPONSE_FORMAT_EXTRA_BODY_KEYS,
        NATIVE_EXTRA_BODY_KEYS,
        OWNED_EXTRA_BODY_KEYS,
        REFUSED_EXTRA_BODY_KEYS,
        REJECTED_EXTRA_BODY_KEYS,
        TEXT_ONLY_EXTRA_BODY_KEYS,
    )

    model_fields = set(CreateModelInteraction.model_fields)
    agent_fields = set(CreateAgentInteraction.model_fields)
    generation_fields = set(GenerationConfig.model_fields)

    assert set(OWNED_EXTRA_BODY_KEYS) <= model_fields
    assert set(REJECTED_EXTRA_BODY_KEYS) <= model_fields
    assert set(LEGACY_RESPONSE_FORMAT_EXTRA_BODY_KEYS) <= model_fields
    assert set(FALSE_ONLY_EXTRA_BODY_KEYS) <= model_fields
    assert set(TEXT_ONLY_EXTRA_BODY_KEYS) <= model_fields
    assert set(NATIVE_EXTRA_BODY_KEYS) <= model_fields
    assert set(GENERATION_CONFIG_REJECTED_KEYS) <= generation_fields

    model_lifecycle = {
        "cached_content",
        "previous_interaction_id",
        "environment",
        "webhook_config",
    }
    agent_lifecycle = {"agent", "agent_config"}
    assert model_lifecycle <= model_fields
    assert agent_lifecycle <= agent_fields
    assert set(REFUSED_EXTRA_BODY_KEYS) == model_lifecycle | agent_lifecycle

    # The schema-free JSON mechanism is a text response format whose schema is absent.
    text_fields = TextResponseFormat.model_fields
    assert {"type", "mime_type", "schema_"} == set(text_fields)
    assert text_fields["schema_"].alias == "schema"

    # Temperature is a declared native child from google-genai 3.x, and GenMaster keeps
    # it as a pass-through extra rather than a curated control. The transport tests pin
    # the body-merge route that carries a composed generation_config container.
    assert "temperature" in generation_fields
    assert GenerationConfig.model_config.get("extra") == "allow"


def test_gemini_thinking_level_surface() -> None:
    from google.genai import types
    from google.genai._gaos.types.interactions import generationconfig

    # Sync path: generate() sends this inside generation_config.
    assert "thinking_level" in generationconfig.GenerationConfig.model_fields

    # Batch path: _batch_generate_content_request() nests thinking under
    # thinking_config and spells the level uppercase.
    assert "thinking_config" in types.GenerateContentConfig.model_fields
    assert "thinking_level" in types.ThinkingConfig.model_fields
    assert {level.value for level in types.ThinkingLevel} >= {
        "MINIMAL",
        "LOW",
        "MEDIUM",
        "HIGH",
    }


def test_gemini_response_format_surface() -> None:
    from google.genai import types

    # Batch path: _batch_generate_content_request() hand-spells
    # generation_config.response_format because the generateContent config type the
    # batch wire consumes has no response_format field for the SDK to dump for us.
    # If the SDK gains it there, prefer building through the SDK.
    assert "response_format" not in types.GenerateContentConfig.model_fields
    assert "text" in types.ResponseFormat.model_fields
    text_fields = types.TextResponseFormat.model_fields
    assert text_fields["mime_type"].alias == "mimeType"
    assert text_fields["jsonSchema"].alias == "schema"


def test_gemini_media_resolution_surface() -> None:
    from google.genai import types
    from google.genai._gaos.types.interactions import (
        AudioContent,
        DocumentContent,
        ImageContent,
        VideoContent,
    )

    # Sync path: generate() sets resolution per input part via _interaction_input(),
    # on image and video parts only. Document parts also declare the field; GenMaster
    # does not send it there. Audio parts lack it and are extra="allow", so a stray key
    # would be forwarded to the provider rather than dropped — the client-side filter
    # is the only guard.
    for cls in (ImageContent, VideoContent, DocumentContent):
        assert "resolution" in cls.model_fields
    assert "resolution" not in AudioContent.model_fields
    assert AudioContent.model_config.get("extra") == "allow"

    # Batch path: Part.media_resolution is a different wire shape whose level
    # enum cannot express ultra_high — this is what ensure_batch_supported()
    # rejects media_resolution for.
    assert "media_resolution" in types.Part.model_fields
    assert "ULTRA_HIGH" not in types.MediaResolution.__members__


# --- google-genai: Batches API -----------------------------------------------


def test_gemini_batches_api_surface() -> None:
    from google.genai.batches import Batches

    # submit_batch(): batches.create(model=..., src=..., config=...)
    _accepts(Batches.create, "model", "src", "config")
    # get_batch(): batches.get(name=...)
    _accepts(Batches.get, "name")
    # list_batches_by_display_name(): batches.list() with no arguments.
    _accepts(Batches.list)


def test_gemini_batch_job_fields() -> None:
    from google.genai import types

    # _batch_status() and the runs/batch.py collection path read these.
    for field in ("name", "state", "display_name", "dest", "error"):
        assert field in types.BatchJob.model_fields
    # download path: BatchJob.dest.file_name carries the result file.
    assert "file_name" in types.BatchJobDestination.model_fields


# --- openai: Chat Completions API --------------------------------------------


def test_openai_chat_completions_create_surface() -> None:
    from openai.resources.chat.completions.completions import Completions

    # OpenAICompatibleConnector.generate() passes exactly these keywords: the owned
    # identity/content keys plus the recognized natives extras can be consumed into.
    _accepts(
        Completions.create,
        "model",
        "messages",
        "max_tokens",
        "max_completion_tokens",
        "reasoning_effort",
        "response_format",
        "seed",
        "prompt_cache_key",
        "prompt_cache_options",
        "extra_body",
    )


def test_openai_compatible_extra_body_rule_keys_are_real_parameters() -> None:
    import inspect

    from openai.resources.chat.completions.completions import Completions

    from genmaster.providers.openai_compatible import (
        FALSE_ONLY_EXTRA_BODY_KEYS,
        INTEGER_ONE_ONLY_EXTRA_BODY_KEYS,
        OWNED_EXTRA_BODY_KEYS,
        REJECTED_EXTRA_BODY_KEYS,
    )

    params = set(inspect.signature(Completions.create).parameters)
    missing = [
        key
        for key in (
            *OWNED_EXTRA_BODY_KEYS,
            *REJECTED_EXTRA_BODY_KEYS,
            *FALSE_ONLY_EXTRA_BODY_KEYS,
            *INTEGER_ONE_ONLY_EXTRA_BODY_KEYS,
        )
        if key not in params
    ]
    assert not missing, (
        f"extra_body restriction keys {missing} are not chat.completions.create parameters"
    )


# --- openai: Responses API ---------------------------------------------------


def test_openai_responses_create_surface() -> None:
    from openai.resources.responses.responses import Responses

    # OpenAIConnector.generate() passes exactly these keywords.
    _accepts(
        Responses.create,
        "model",
        "input",
        "instructions",
        "max_output_tokens",
        "reasoning",
        "text",
        "prompt_cache_key",
        "prompt_cache_options",
        "store",
        "extra_body",
    )


def test_openai_extra_body_rule_keys_are_real_parameters() -> None:
    import inspect

    from openai.resources.responses.responses import Responses

    from genmaster.providers.openai import (
        FALSE_ONLY_EXTRA_BODY_KEYS,
        OWNED_EXTRA_BODY_KEYS,
        REFUSED_EXTRA_BODY_KEYS,
        REJECTED_EXTRA_BODY_KEYS,
    )

    params = set(inspect.signature(Responses.create).parameters)
    missing = [
        key
        for key in (
            *OWNED_EXTRA_BODY_KEYS,
            *REJECTED_EXTRA_BODY_KEYS,
            *FALSE_ONLY_EXTRA_BODY_KEYS,
            *(key for key in REFUSED_EXTRA_BODY_KEYS if key != "seed"),
        )
        if key not in params
    ]
    assert not missing, f"extra_body restriction keys {missing} are not responses.create parameters"
    # Seed deliberately travels as a residual extra even though the installed SDK has
    # no native Responses parameter: the endpoint, not GenMaster, decides its meaning.
    assert "seed" not in REFUSED_EXTRA_BODY_KEYS
    assert "seed" not in params


def test_extra_body_mode_scoping_matches_the_installed_sdk() -> None:
    """Pin which method owns each restricted key, so the per-format rules stay honest.

    The adapters declare one restriction table per SDK surface. ``n``,
    ``max_completion_tokens``, ``functions``, ``function_call``, ``modalities`` and
    ``audio`` exist only on Chat Completions, and ``background`` only on Responses. If an
    SDK upgrade moves one of these, the restriction tables must be re-derived instead of
    staying silently wrong in either direction.
    """

    from openai.resources.chat.completions.completions import Completions
    from openai.resources.responses.responses import Responses

    chat = set(inspect.signature(Completions.create).parameters)
    responses = set(inspect.signature(Responses.create).parameters)

    for key in (
        "n",
        "max_completion_tokens",
        "functions",
        "function_call",
        "modalities",
        "audio",
    ):
        assert key in chat and key not in responses, key
    assert "background" in responses
    assert "background" not in chat
    for key in ("stream", "stream_options", "tools", "tool_choice", "parallel_tool_calls"):
        assert key in chat and key in responses, key
