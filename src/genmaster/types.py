"""Canonical literal types for GenMaster."""

from typing import Literal

PromptMode = Literal["default", "customized"]
ApiFormat = Literal["gemini", "openai-responses", "openai-chat"]
JobStatus = Literal[
    "pending",
    "sending",
    "completed",
    "failed_request",
    "failed_validation",
    "skipped",
]

ResumeScope = Literal["unfinished", "pending"]

SchemaMode = Literal["schema-in-request", "schema-in-prompt"]
