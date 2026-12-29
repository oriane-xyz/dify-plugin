from collections.abc import Generator
import json
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from oriane_client import OrianeError, acquire_profiles


class AcquireProfilesTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        api_key = str((self.runtime.credentials or {}).get("api_key") or "")
        try:
            result = acquire_profiles(api_key, dict(tool_parameters or {}))
        except OrianeError as exc:
            yield self.create_json_message({"error": str(exc)})
            yield self.create_text_message(f"Error: {exc}")
            return
        yield self.create_json_message(result)
        yield self.create_text_message(json.dumps(result, ensure_ascii=False))
