"""Opt-in live evidence for the production Gemini Interactions path."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.gemini import GeminiConnector, prepare_request
from genmaster.providers.models import GenerationFilePart, ProviderRequest

_LIVE_OPT_IN = os.environ.get("GENMASTER_LIVE_GEMINI") == "1"
_GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        not _LIVE_OPT_IN,
        reason="set GENMASTER_LIVE_GEMINI=1 to opt into live Gemini smoke tests",
    ),
    pytest.mark.skipif(
        not _GEMINI_API_KEY,
        reason="set GEMINI_API_KEY to opt into live Gemini smoke tests",
    ),
]


_TINY_PDF = b"""%PDF-1.4
1 0 obj
<< /Type /Catalog /Pages 2 0 R >>
endobj
2 0 obj
<< /Type /Pages /Kids [3 0 R] /Count 1 >>
endobj
3 0 obj
<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] >>
endobj
trailer
<< /Root 1 0 R >>
%%EOF
"""


def _request(
    *,
    request_text: str,
    structured_output: bool = False,
    schema: dict[str, object] | None = None,
    file_parts: tuple[GenerationFilePart, ...] = (),
) -> ProviderRequest:
    return ProviderRequest(
        job_id="live-gemini-smoke",
        request_text=request_text,
        structured_output=structured_output,
        schema=schema,
        system_instruction=None,
        file_parts=file_parts,
        schema_mode="schema-in-request",
    )


def test_gemini_37_live_interactions_text_and_pdf_structured(tmp_path: Path) -> None:
    """Exercise one text and one PDF plus structured Interactions request."""

    generation = RecipeGenerationConfig(
                     api_key_env="GEMINI_API_KEY",
        model="gemini-3.7-flash",
        # Gemini 3 thinking consumes the output budget; a tiny cap returns
        # status 'incomplete' even when visible text was produced.
        max_output_tokens=512,
    )
    connector = GeminiConnector(
        generation=generation,
        api_key=_GEMINI_API_KEY,
    )

    text_response = connector.generate(
        prepare_request(
            _request(request_text="Reply with one short sentence confirming this smoke test."),
            generation,
        )
    )
    assert text_response.text.strip()

    pdf_path = tmp_path / "smoke.pdf"
    pdf_path.write_bytes(_TINY_PDF)
    schema = {
        "type": "object",
        "properties": {"title": {"type": "string"}},
        "required": ["title"],
    }
    structured_response = connector.generate(
        prepare_request(
            _request(
                request_text="Read the attached PDF and return its title as JSON.",
                structured_output=True,
                schema=schema,
                file_parts=(
                    GenerationFilePart(
                        path=pdf_path,
                        mime_type="application/pdf",
                        display_name="smoke.pdf",
                    ),
                ),
            ),
            generation,
        )
    )
    structured_payload = json.loads(structured_response.text)
    assert isinstance(structured_payload, dict)
    assert isinstance(structured_payload.get("title"), str)
