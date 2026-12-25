"""Interface for runtime system settings.

Every method takes one AppReqCtx. Keys and values are read from and written to
ctx.req.ctxData: "key" (str) and "value" (any JSON value) for set_setting, and
"key" for get_setting.
"""

from abc import ABC, abstractmethod
from typing import Any

from common.dtos.app_dtos import AppReqCtx


class SystemSettingsDao(ABC):
    @abstractmethod
    def load_all(self, ctx: AppReqCtx) -> dict[str, Any]:
        """Read the whole store into the in-memory cache. Call once at app start."""

    @abstractmethod
    def refresh_cache(self, ctx: AppReqCtx) -> dict[str, Any]:
        """Re-read the store from disk or DB and replace the cache."""

    @abstractmethod
    def get_settings(self, ctx: AppReqCtx) -> dict[str, Any]:
        """Return all settings from the cache."""

    @abstractmethod
    def get_setting(self, ctx: AppReqCtx) -> Any:
        """Return one setting from the cache (ctx.req.ctxData["key"]), or None."""

    @abstractmethod
    def set_setting(self, ctx: AppReqCtx) -> None:
        """Persist and cache one setting (ctx.req.ctxData["key"], ["value"])."""
