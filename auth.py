"""
Authentication module for Microsoft Fabric Data Agent API.

Uses azure-identity for interactive browser login — no Azure AD app
registration required.  Tokens are cached persistently so you only
log in once.
"""

import logging

from azure.identity import InteractiveBrowserCredential, TokenCachePersistenceOptions

logger = logging.getLogger(__name__)

FABRIC_SCOPE = "https://api.fabric.microsoft.com/.default"

# Persistent cache so tokens survive process restarts
_cache_options = TokenCachePersistenceOptions(name="openclaw-fabric")

_credential: InteractiveBrowserCredential | None = None


def _get_credential() -> InteractiveBrowserCredential:
    """Return a shared credential instance (lazy-initialised)."""
    global _credential
    if _credential is None:
        _credential = InteractiveBrowserCredential(
            cache_persistence_options=_cache_options,
        )
        logger.info("Credential initialised (interactive browser flow)")
    return _credential


def get_token() -> str:
    """Return a valid access token for the Fabric Data Agent API.

    First call opens a browser for login.  Subsequent calls return a
    cached / silently-refreshed token — no interaction needed.
    """
    credential = _get_credential()
    token = credential.get_token(FABRIC_SCOPE)
    logger.info("Token acquired (expires in %d s)", token.expires_on)
    return token.token
