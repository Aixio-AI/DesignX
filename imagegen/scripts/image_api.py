#!/usr/bin/env python3
"""Select a configured image API and pass the request to its adapter."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit

if __package__:
    from .image_output import utf8_console
else:
    from image_output import utf8_console


SCRIPTS = Path(__file__).resolve().parent
COMMANDS = ("generate", "edit", "generate-batch")


@dataclass(frozen=True)
class Adapter:
    script: str
    key_vars: tuple[str, ...]
    commands: tuple[str, ...]


ADAPTERS = {
    "openai": Adapter("image_gen.py", ("OPENAI_API_KEY",), COMMANDS),
    "gemini": Adapter(
        "gemini_image.py", ("GEMINI_API_KEY", "GOOGLE_API_KEY"), ("generate", "edit")
    ),
    "modelscope": Adapter(
        "modelscope_image.py", ("MODELSCOPE_API_KEY", "MODELSCOPE_TOKEN"), ("generate",)
    ),
    "compatible": Adapter(
        "compatible_image.py", ("DESIGNX_IMAGE_API_KEY",), ("generate", "edit")
    ),
}


class ProfileError(Exception):
    """An actionable configuration error without raw JSON or credentials."""


@dataclass(frozen=True)
class Profile:
    provider: str
    model: str | None
    prefer_api: bool
    base_url: str | None
    api_key: str | None = field(repr=False)
    api_key_file: Path | None = field(repr=False)
    api_key_env: str | None = None

    def configured_key(self, adapter: Adapter | None) -> str | None:
        if self.api_key:
            return self.api_key
        if self.api_key_env:
            return os.getenv(self.api_key_env, "").strip() or None
        if adapter and self.base_url is None:
            return env_key(adapter)
        return None

    def has_credential(self, adapter: Adapter | None) -> bool:
        if self.api_key_file is not None:
            return self.api_key_file.is_file()
        return bool(self.configured_key(adapter))

    def anonymous_local(self) -> bool:
        return (
            self.provider == "compatible"
            and is_loopback(self.base_url or "")
            and not (self.api_key or self.api_key_file or self.api_key_env)
        )

    def credential(self, adapter: Adapter) -> str | None:
        if self.api_key_file is None:
            return self.configured_key(adapter)
        try:
            key = self.api_key_file.read_text(encoding="utf-8-sig").strip()
        except (OSError, UnicodeError):
            raise ProfileError("The configured api_key_file could not be read.") from None
        return validate_key(key, "api_key_file")


def env_key(adapter: Adapter) -> str | None:
    for name in adapter.key_vars:
        key = os.getenv(name, "").strip()
        if key:
            return key
    return None


def validate_key(key: str, field_name: str) -> str:
    if not key or any(ch.isspace() or not ch.isprintable() for ch in key):
        raise ProfileError(f"{field_name} must contain a single API key.")
    return key


def optional_text(values: dict, name: str) -> str | None:
    value = values.get(name)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ProfileError(f"{name} must be a non-empty string.")
    return value.strip()


def is_loopback(base_url: str) -> bool:
    return urlsplit(base_url).hostname in {"localhost", "127.0.0.1", "::1"}


def validate_base_url(base_url: str) -> None:
    invalid = (
        "base_url must be an HTTPS API URL or an HTTP loopback URL, "
        "without credentials, a query, or a fragment."
    )
    try:
        url = urlsplit(base_url)
        hostname = url.hostname
        port = url.port
    except ValueError:
        raise ProfileError(invalid) from None
    if (
        not hostname
        or port == 0
        or url.username is not None
        or url.password is not None
        or "?" in base_url
        or "#" in base_url
        or "\\" in base_url
        or any(ch.isspace() or not ch.isprintable() for ch in base_url)
        or (url.scheme != "https" and not (url.scheme == "http" and is_loopback(base_url)))
    ):
        raise ProfileError(invalid)


def load_profile(explicit_path: str | None) -> Profile | None:
    configured_path = explicit_path or os.getenv("DESIGNX_IMAGEGEN_CONFIG")
    if configured_path:
        path = Path(configured_path).expanduser()
    else:
        config_home = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config").expanduser()
        path = config_home / "designx" / "imagegen.json"
    try:
        values = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        if not configured_path:
            return None
        raise ProfileError("The selected image API profile was not found.") from None
    except (OSError, UnicodeError):
        raise ProfileError("The image API profile could not be read.") from None
    except json.JSONDecodeError as exc:
        raise ProfileError(
            f"The image API profile contains invalid JSON on line {exc.lineno}."
        ) from None
    if not isinstance(values, dict):
        raise ProfileError("The image API profile must be a JSON object.")

    provider = optional_text(values, "provider")
    if provider is None or not re.fullmatch(r"[a-z][a-z0-9_-]*", provider):
        raise ProfileError(
            "provider must be a lowercase identifier, such as openai, gemini, modelscope, or compatible."
        )
    model = optional_text(values, "model")
    if model is not None and any(ch.isspace() or not ch.isprintable() for ch in model):
        raise ProfileError("model must be a single model identifier.")
    prefer_api = values.get("prefer_api", False)
    if not isinstance(prefer_api, bool):
        raise ProfileError("prefer_api must be true or false.")

    base_url = optional_text(values, "base_url")
    if provider == "compatible" and not base_url:
        raise ProfileError("Set base_url explicitly for a compatible image endpoint.")
    if base_url is not None:
        if provider in {"gemini", "modelscope"}:
            raise ProfileError("The selected provider uses a fixed API endpoint.")
        validate_base_url(base_url)

    api_key = optional_text(values, "api_key")
    key_path = optional_text(values, "api_key_file")
    api_key_env = optional_text(values, "api_key_env")
    if sum(value is not None for value in (api_key, key_path, api_key_env)) > 1:
        raise ProfileError("Use only one of api_key, api_key_file, and api_key_env.")
    if api_key_env is not None and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", api_key_env):
        raise ProfileError("api_key_env must name an environment variable.")
    if api_key is not None:
        validate_key(api_key, "api_key")
    api_key_file = path.parent / Path(key_path).expanduser() if key_path else None
    return Profile(provider, model, prefer_api, base_url, api_key, api_key_file, api_key_env)


def print_status(profile: Profile | None) -> None:
    adapter = ADAPTERS.get(profile.provider) if profile else None
    status = {
        "profile_present": profile is not None,
        "provider": profile.provider if profile else None,
        "model": profile.model if profile else None,
        "prefer_api": profile.prefer_api if profile else False,
        "credential_configured": profile.has_credential(adapter) if profile else False,
        "anonymous_local": profile.anonymous_local() if profile else False,
        "supported_commands": list(adapter.commands) if adapter else [],
    }
    print(json.dumps(status))


def run_adapter(profile: Profile, command: str, args: list[str]) -> int:
    adapter = ADAPTERS.get(profile.provider)
    if adapter is None:
        raise ProfileError(
            "No bundled adapter is available for the configured provider. Use its documented image API."
        )
    if command not in adapter.commands:
        supported_commands = ", ".join(adapter.commands)
        raise ProfileError(f"{profile.provider} supports these commands: {supported_commands}.")

    needs_key = not any(arg in {"--dry-run", "-h", "--help"} for arg in args)
    key = profile.credential(adapter) if needs_key else None
    if needs_key and key is None and not profile.anonymous_local():
        raise ProfileError(f"Configure an API key for {profile.provider} before running the image API.")

    env = os.environ.copy()
    for item in ADAPTERS.values():
        for name in item.key_vars:
            env.pop(name, None)
    if key is not None:
        env[adapter.key_vars[0]] = validate_key(key, "The API credential")
    if profile.provider == "compatible":
        env["DESIGNX_IMAGE_BASE_URL"] = profile.base_url
    if profile.provider == "openai":
        env.pop("OPENAI_LOG", None)
        if profile.base_url is None:
            env.pop("OPENAI_BASE_URL", None)
        else:
            env["OPENAI_BASE_URL"] = profile.base_url

    has_model = any(arg == "--model" or arg.startswith("--model=") for arg in args)
    model_args = ["--model", profile.model] if profile.model and not has_model else []
    # Always use UTF-8 for redirected streams, including Windows tool runners.
    env["PYTHONIOENCODING"] = "utf-8"
    invocation = [sys.executable, "-X", "utf8", str(SCRIPTS / adapter.script), command, *model_args, *args]
    if key is None:
        return subprocess.run(invocation, env=env, check=False).returncode

    # The legacy OpenAI runner may print an error body that echoes the key.
    with subprocess.Popen(
        invocation, env=env, stderr=subprocess.PIPE, encoding="utf-8", errors="replace"
    ) as process:
        assert process.stderr is not None
        for line in process.stderr:
            sys.stderr.write(line.replace(key, "[redacted]"))
        return process.wait()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Inspect a DesignX image API profile or invoke its bundled adapter.",
        allow_abbrev=False,
    )
    parser.add_argument("--config", metavar="PATH", help="Select an image API profile for this command")
    parser.add_argument("command", choices=("status", *COMMANDS))
    parser.add_argument("args", nargs=argparse.REMAINDER, help="Options for the selected provider")
    args = parser.parse_args(argv)
    if args.command == "status" and args.args:
        parser.error("status takes no provider options")
    try:
        profile = load_profile(args.config)
        if args.command == "status":
            print_status(profile)
            return 0
        if profile is None:
            raise ProfileError("Select an image API profile with --config or DESIGNX_IMAGEGEN_CONFIG.")
        return run_adapter(profile, args.command, args.args)
    except ProfileError as exc:
        parser.exit(2, f"Error: {exc}\n")


if __name__ == "__main__":
    utf8_console()
    raise SystemExit(main())
