"""Configuration management for OpenClaw Data Agent.

Loads settings from .env file and environment variables (env vars take precedence).
"""

import os
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

# Load .env from project root (env vars override .env values)
_env_path = Path(__file__).resolve().parent / ".env"
load_dotenv(_env_path, override=False)


@dataclass
class Settings:
    """Application settings loaded from environment variables / .env file."""

    # Required
    FABRIC_WORKSPACE_ID: str = ""
    FABRIC_AGENT_ID: str = ""

    # Optional (with defaults)
    FABRIC_API_VERSION: str = "2024-05-01-preview"
    FABRIC_AI_SKILL_STAGE: str = "production"

    _REQUIRED_FIELDS = frozenset({
        "FABRIC_WORKSPACE_ID",
        "FABRIC_AGENT_ID",
    })

    def __init__(self) -> None:
        for f in fields(self):
            env_val = os.environ.get(f.name)
            if env_val is not None:
                setattr(self, f.name, env_val)

    def validate(self) -> None:
        """Raise ValueError if any required config values are missing."""
        missing = [
            name for name in self._REQUIRED_FIELDS if not getattr(self, name, "")
        ]
        if missing:
            raise ValueError(
                "Missing required configuration values: "
                + ", ".join(sorted(missing))
                + ". Set them in the .env file or as environment variables."
            )


settings = Settings()
