"""Per-format parameter contract declarations: the two-bucket field ownership model.

Every generation field is classified exactly once. Curated fields are ones GenMaster
owns: identity (api_format, model, base_url), execution controls (concurrency,
retry_count, timeout_seconds, api_key_env), and the common/coordinated controls each
format's contract must explicitly handle or refuse (max_output_tokens, thinking_level,
media_resolution, strict_schema). Everything else is pass-through: extra_body. The
demoted seed/cache keys left the model entirely in the 2026-09-27 contract revision; the
raw-YAML audit keeps their moved-to-extra_body remedy.

This module holds only data declarations and pure helpers. It deliberately imports no
format module at module level so the connectors can declare their CONTRACT here without
an import cycle; providers/registry.py assembles FORMATS from those declarations.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from genmaster.errors import GenerationConfigError, OtherAddressError
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.models import PreparedRequest, ProviderRequest
from genmaster.types import ApiFormat

# The curated controls every format contract must decide: handled with an exact
# translation, or refused with a remedy that names the correction.
CURATED_CONTROL_FIELDS: tuple[str, ...] = (
    "max_output_tokens",
    "thinking_level",
    "media_resolution",
    "strict_schema",
)

IDENTITY_FIELDS: tuple[str, ...] = ("api_format", "model", "base_url")
EXECUTION_FIELDS: tuple[str, ...] = (
    "concurrency", "retry_count", "timeout_seconds", "api_key_env"
)
PASS_THROUGH_FIELDS: tuple[str, ...] = ("extra_body",)

# Removed from the curated set on 2026-09-27: pass-through extras now. They are no
# longer model fields at all — the recipe YAML audit (project/service.py) reads raw
# keys and refuses them with the moved-to-extra_body remedy, and the lenient
# historical reader tolerates them in frozen v1 configs via pydantic's extra="ignore".
DEMOTED_GENERATION_KEYS: tuple[str, ...] = ("seed", "cache_enabled", "cache_ttl_seconds")

DEMOTED_KEYS_REMEDY = (
    "Generation setting(s) {keys} in {location} moved to generation.extra_body: seed "
    "and cache controls are extra settings now, not curated ones — "
    "GenMaster forwards them without owning their meaning. Remove them and put "
    "provider-specific knobs under generation.extra_body instead (Gemini batch "
    "refuses extra settings). See docs/cli-reference.md."
)


@dataclass(frozen=True)
class ControlDisposition:
    """One format's answer for one curated control: handled, or refused with a remedy.

    The remedy states whether any pass-through route remains; media_resolution and
    Gemini strict_schema have none, and their remedies say so.
    """

    handled: bool
    remedy: str | None = None


@dataclass(frozen=True)
class FormatContract:
    """One api_format's declarations: a disposition per curated control plus the
    endpoint rule. Extras rules stay ordinary functions reached through the registry's
    validator, not a second declarative copy.

    ``prepare_request`` is the format's credential-free preparation: it fixes the
    effective native parameters and attachment plan for one row, once, so evidence
    and dispatch read the same values. ``prepare_batch_request`` is the same for the
    batch wire shape where one exists (Gemini's generateContent builder); None means
    the format has no batch path.

    The ``suggested_*`` tuples are authoring hints for the open-string controls
    (thinking_level, media_resolution): any non-empty string is accepted, these are
    the values the format documents and guided authoring offers beside a custom entry.

    ``fixed_request_fields`` names the request fields the connector writes on every
    dispatch outside the prepared parameters — fixed execution policy such as the
    Responses ``store: false``. Previews disclose them next to the tuning fields, so
    the declaration lives here where the format owns its wire spelling.
    ``fixed_batch_request_fields`` is the same disclosure for the batch wire shape;
    the Gemini batch line carries no ``store``, so it declares none.

    ``account_settings`` names the headers a request to one base URL takes from the
    user's shell, so previews disclose those too. It gives names, never values.
    """

    api_format: ApiFormat
    dispositions: dict[str, ControlDisposition]
    allows_base_url: bool
    prepare_request: Callable[[ProviderRequest, RecipeGenerationConfig], PreparedRequest]
    prepare_batch_request: Callable[
        [ProviderRequest, RecipeGenerationConfig], PreparedRequest
    ] | None = None
    suggested_thinking_levels: tuple[str, ...] = ()
    suggested_media_resolutions: tuple[str, ...] = ()
    default_base_url: str | None = None
    fixed_request_fields: tuple[tuple[str, Any], ...] = ()
    fixed_batch_request_fields: tuple[tuple[str, Any], ...] = ()
    account_settings: Callable[[str | None], list[str]] | None = None


def demoted_generation_keys_error(found: Sequence[str], *, location: str) -> GenerationConfigError:
    """The specific remedy for the demoted seed/cache keys, shared by the YAML audit
    and the configuration validator so both paths say the same thing."""

    keys = ", ".join(sorted(found))
    return GenerationConfigError(DEMOTED_KEYS_REMEDY.format(keys=keys, location=location))


def validate_endpoint_rules(generation: RecipeGenerationConfig, contract: FormatContract) -> None:
    """A custom endpoint is a plain absolute HTTPS URL, or HTTP on a literal loopback host."""

    if generation.base_url and not contract.allows_base_url:
        raise GenerationConfigError(
            f"api_format {generation.api_format} takes no base_url. Clear base_url, "
            "or choose a format that accepts a custom endpoint."
        )
    if not generation.base_url:
        return

    base_url = generation.base_url
    if any(character.isspace() for character in base_url):
        raise GenerationConfigError(
            "Custom base_url must be an absolute HTTPS URL, or HTTP on a loopback host."
        )
    try:
        parsed = urlsplit(base_url)
        hostname = parsed.hostname
        parsed.port
    except ValueError as error:
        raise GenerationConfigError(
            "Custom base_url must be an absolute HTTPS URL, or HTTP on a loopback host."
        ) from error

    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or hostname is None
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise GenerationConfigError(
            "Custom base_url must be an absolute HTTPS URL, or HTTP on a loopback host."
        )

    if "?" in base_url or "#" in base_url:
        raise GenerationConfigError(
            "Custom base_url must not carry a query string or a fragment: each request adds "
            "its own path to the end of the address. Give the address without ? or #."
        )

    if parsed.scheme == "http" and not _is_loopback_literal(hostname):
        raise GenerationConfigError(
            "Custom base_url must use HTTPS unless its literal host is loopback."
        )


def on_this_computer(base_url: str | None) -> bool:
    """Whether requests to this address stay on a literal loopback host."""

    try:
        hostname = urlsplit(base_url or "").hostname
    except ValueError:
        return False
    return hostname is not None and _is_loopback_literal(hostname)


# For an SDK that looks in the shell for a key when it is given none.
NO_KEY = "no-key"


def _is_loopback_literal(hostname: str) -> bool:
    if hostname.lower() == "localhost":
        return True
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        return False
    if address.version == 4:
        return address in ipaddress.ip_network("127.0.0.0/8")
    return address == ipaddress.IPv6Address("::1")


def stay_at(base_url: str, *, family: str | None = None) -> Callable[[Any], None]:
    """An HTTP client hook that refuses a request to any address but the recipe's.

    The user approved one address. A service can answer with a redirect, or with a link to
    upload to, and the SDKs would follow it with the row and sometimes the key. ``family`` is
    a host suffix whose HTTPS hosts all belong to the same service.
    """

    home = _origin(base_url)

    def check(request: Any) -> None:
        target = _origin(str(request.url))
        scheme, host, _ = target
        if target == home or (family and scheme == "https" and host.endswith(family)):
            return
        raise OtherAddressError(
            f"The service at {_shown(home)} tried to pass this request on to {_shown(target)}. "
            "GenMaster sends only to the address in the recipe, so nothing went there. If the "
            "service has moved, change the recipe's base URL."
        )

    return check


def _origin(url: str) -> tuple[str, str, int | None]:
    parsed = urlsplit(url)
    port = parsed.port or {"http": 80, "https": 443}.get(parsed.scheme)
    return parsed.scheme, (parsed.hostname or "").lower(), port


def _shown(origin: tuple[str, str, int | None]) -> str:
    scheme, host, port = origin
    usual = port in (None, {"http": 80, "https": 443}.get(scheme))
    host = f"[{host}]" if ":" in host else host
    return f"{scheme}://{host}" + ("" if usual else f":{port}")


def loopback_proxy_mounts(base_url: str) -> dict[str, None] | None:
    """HTTP client mounts that reach a loopback base URL directly; None for other hosts.

    The SDKs' HTTP client reads proxy settings from the environment and, on macOS and
    Windows, from the system, but not the system's bypass list, so it would send loopback
    traffic (and the request's data and key) to a configured proxy. Remote endpoints keep
    the user's proxy.
    """
    hostname = urlsplit(base_url).hostname
    if hostname is None or not _is_loopback_literal(hostname):
        return None
    host = f"[{hostname}]" if ":" in hostname else hostname
    return {f"all://{host}": None}
