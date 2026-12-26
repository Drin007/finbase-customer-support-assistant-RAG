import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.config import settings


def mask_key(key: Optional[str]) -> str:
    if not key:
        return ""
    key = key.strip()
    if len(key) <= 8:
        return "••••" + key[-2:]
    return f"{key[:4]}••••{key[-4:]}"


class AKMService:
    """API Key Manager (AKM) with dynamic model discovery for Gemini & Groq (zero hardcoding)."""

    SUPPORTED_PROVIDERS = ("gemini", "groq")

    def __init__(self, store_path: Optional[str] = None):
        self.store_path = Path(store_path or settings.AKM_STORE_PATH)
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self._model_cache: Dict[str, Tuple[float, List[Dict[str, Any]]]] = {}
        self._cache_ttl_sec = 300

    def _read_store(self) -> Dict[str, Any]:
        if not self.store_path.exists():
            return {"keys": {}, "default_provider": "", "default_model": ""}
        try:
            return json.loads(self.store_path.read_text(encoding="utf-8"))
        except Exception:
            return {"keys": {}, "default_provider": "", "default_model": ""}

    def _write_store(self, data: Dict[str, Any]) -> None:
        self.store_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def get_key(self, provider: str) -> str:
        provider = provider.lower().strip()
        store = self._read_store()
        saved = store.get("keys", {}).get(provider, "").strip()
        if saved:
            return saved
        if provider == "gemini":
            return settings.GEMINI_API_KEY.strip()
        if provider == "groq":
            return settings.GROQ_API_KEY.strip()
        return ""

    def set_key(self, provider: str, api_key: str) -> Dict[str, Any]:
        provider = provider.lower().strip()
        if provider not in self.SUPPORTED_PROVIDERS:
            raise ValueError(f"Unsupported provider '{provider}'. Supported: {self.SUPPORTED_PROVIDERS}")
        store = self._read_store()
        store.setdefault("keys", {})[provider] = api_key.strip()
        if not store.get("default_provider") and api_key.strip():
            store["default_provider"] = provider
        self._write_store(store)
        self._model_cache.pop(provider, None)
        return self.get_status()

    def delete_key(self, provider: str) -> Dict[str, Any]:
        provider = provider.lower().strip()
        store = self._read_store()
        store.get("keys", {}).pop(provider, None)
        if store.get("default_provider") == provider:
            store["default_provider"] = ""
            store["default_model"] = ""
        self._write_store(store)
        self._model_cache.pop(provider, None)
        return self.get_status()

    def set_defaults(self, provider: str, model: str) -> Dict[str, Any]:
        provider = provider.lower().strip()
        store = self._read_store()
        store["default_provider"] = provider
        store["default_model"] = model.strip()
        self._write_store(store)
        return self.get_status()

    def get_defaults(self) -> Tuple[str, str]:
        store = self._read_store()
        default_provider = store.get("default_provider") or settings.DEFAULT_LLM_PROVIDER
        default_model = store.get("default_model") or settings.DEFAULT_LLM_MODEL
        if not default_provider:
            for p in self.SUPPORTED_PROVIDERS:
                if self.get_key(p):
                    default_provider = p
                    break
        return default_provider, default_model

    def get_status(self) -> Dict[str, Any]:
        default_provider, default_model = self.get_defaults()
        providers = {}
        any_connected = False
        for p in self.SUPPORTED_PROVIDERS:
            key = self.get_key(p)
            configured = bool(key)
            if configured:
                any_connected = True
            source = "akm_store" if self._read_store().get("keys", {}).get(p) else ("env" if key else "none")
            providers[p] = {
                "provider": p,
                "configured": configured,
                "masked_key": mask_key(key),
                "source": source,
            }
        return {
            "akm_connected": any_connected,
            "default_provider": default_provider,
            "default_model": default_model,
            "providers": providers,
        }

    async def fetch_models(self, provider: str, force_refresh: bool = False) -> Dict[str, Any]:
        provider = provider.lower().strip()
        if provider not in self.SUPPORTED_PROVIDERS:
            raise ValueError(f"Unsupported provider: {provider}")
        api_key = self.get_key(provider)
        if not api_key:
            return {
                "provider": provider,
                "connected": False,
                "models": [],
                "error": f"No {provider.upper()} API key configured in AKM or environment.",
            }

        now = time.time()
        if not force_refresh and provider in self._model_cache:
            ts, cached = self._model_cache[provider]
            if now - ts < self._cache_ttl_sec:
                return {"provider": provider, "connected": True, "models": cached, "cached": True}

        models: List[Dict[str, Any]] = []
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                if provider == "gemini":
                    resp = await client.get(
                        "https://generativelanguage.googleapis.com/v1beta/models",
                        params={"key": api_key, "pageSize": 100},
                    )
                    resp.raise_for_status()
                    payload = resp.json()
                    for item in payload.get("models", []):
                        methods = item.get("supportedGenerationMethods", [])
                        if "generateContent" not in methods:
                            continue
                        raw_name = item.get("name", "")
                        model_id = raw_name.replace("models/", "")
                        lower_id = model_id.lower()
                        if any(
                            skip in lower_id
                            for skip in (
                                "embedding",
                                "imagen",
                                "veo",
                                "aqa",
                                "tts",
                                "robotics",
                                "computer-use",
                                "deep-research",
                                "image",
                                "nano-banana",
                                "lyria",
                                "audio",
                                "transcribe",
                            )
                        ):
                            continue
                        models.append(
                            {
                                "id": model_id,
                                "display_name": item.get("displayName") or model_id,
                                "input_token_limit": item.get("inputTokenLimit"),
                                "output_token_limit": item.get("outputTokenLimit"),
                            }
                        )
                    models.sort(
                        key=lambda m: (
                            0
                            if m["id"] == "gemini-3.5-flash-lite"
                            else 1
                            if m["id"] == "gemini-3.1-flash-lite"
                            else 2
                            if m["id"] == "gemini-3.5-flash"
                            else 3
                            if m["id"] == "gemini-flash-latest"
                            else 4
                            if m["id"].startswith("gemini-3.") or m["id"].startswith("gemini-3-")
                            else 5
                            if m["id"].startswith("gemini-4")
                            else 6
                            if m["id"].startswith("gemini-") and "2.5" not in m["id"]
                            else 7,
                            m["id"],
                        )
                    )
                elif provider == "groq":
                    resp = await client.get(
                        "https://api.groq.com/openai/v1/models",
                        headers={"Authorization": f"Bearer {api_key}"},
                    )
                    resp.raise_for_status()
                    payload = resp.json()
                    for item in payload.get("data", []):
                        if not item.get("active", True):
                            continue
                        model_id = item.get("id", "")
                        lower_id = model_id.lower()
                        if any(
                            skip in lower_id
                            for skip in (
                                "whisper",
                                "distil-whisper",
                                "tts",
                                "playai",
                                "orpheus",
                                "prompt-guard",
                                "llama-guard",
                                "safeguard",
                                "guard",
                                "moderation",
                                "embed",
                            )
                        ):
                            continue
                        models.append(
                            {
                                "id": model_id,
                                "display_name": f"{model_id} ({item.get('owned_by', 'Groq')})",
                                "context_window": item.get("context_window"),
                                "owned_by": item.get("owned_by"),
                            }
                        )
                    models.sort(
                        key=lambda m: (
                            0
                            if "llama-3.3-70b" in m["id"]
                            else 1
                            if "gpt-oss-120b" in m["id"]
                            else 2
                            if "qwen" in m["id"]
                            else 3
                            if "gpt-oss-20b" in m["id"]
                            else 4
                            if "llama-3.1-8b" in m["id"]
                            else 5
                            if "llama" in m["id"]
                            else 6,
                            m["id"],
                        )
                    )
            self._model_cache[provider] = (now, models)
            return {"provider": provider, "connected": True, "models": models, "cached": False}
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:300]
            return {
                "provider": provider,
                "connected": False,
                "models": [],
                "error": f"Provider API returned {exc.response.status_code}: {detail}",
            }
        except Exception as exc:
            return {
                "provider": provider,
                "connected": False,
                "models": [],
                "error": f"Failed to fetch {provider} models: {exc}",
            }

    async def resolve_provider_and_model(
        self,
        provider: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Tuple[str, str, str]:
        default_provider, default_model = self.get_defaults()
        chosen_provider = (provider or default_provider or "").lower().strip()
        if not chosen_provider:
            for p in self.SUPPORTED_PROVIDERS:
                if self.get_key(p):
                    chosen_provider = p
                    break
        if not chosen_provider:
            raise RuntimeError("No LLM API key configured. Add a Gemini or Groq API key in the API Keys (AKM) tab.")

        api_key = self.get_key(chosen_provider)
        if not api_key:
            raise RuntimeError(f"No API key configured for provider '{chosen_provider}'. Configure it in API Keys (AKM).")

        chosen_model = (model or (default_model if chosen_provider == default_provider else "")).strip()
        discovery = await self.fetch_models(chosen_provider)
        discovered_models = discovery.get("models", [])
        discovered_ids = {m["id"] for m in discovered_models}

        if not chosen_model or (discovered_ids and chosen_model not in discovered_ids):
            if not discovered_models:
                raise RuntimeError(
                    discovery.get("error") or f"Could not discover active models for {chosen_provider}."
                )
            chosen_model = discovered_models[0]["id"]
            if chosen_provider == default_provider:
                self.set_defaults(chosen_provider, chosen_model)

        return chosen_provider, chosen_model, api_key


akm_service = AKMService()
