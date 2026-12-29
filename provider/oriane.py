from typing import Any

from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from oriane_client import OrianeError, validate_api_key


class OrianeProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        api_key = str((credentials or {}).get("api_key") or "").strip()
        if not api_key:
            raise ToolProviderCredentialValidationError("Oriane API key is required.")
        try:
            validate_api_key(api_key)
        except OrianeError as exc:
            raise ToolProviderCredentialValidationError(str(exc)) from None
