"""Singleton registry for DAO objects.

Clients ask the factory for an interface and get the one shared implementation.
Add a line to _REGISTRY for each new DAO.
"""

import threading
from typing import Any, Callable, TypeVar

T = TypeVar("T")


class ObjectsFactory:
    _instance: "ObjectsFactory | None" = None
    _lock = threading.Lock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._singletons: dict[type, Any] = {}
                cls._instance._registry: dict[type, Callable[[], Any]] = {}
                cls._instance._register_defaults()
            return cls._instance

    def _register_defaults(self) -> None:
        from core.dao.system.system_settings_dao import SystemSettingsDao
        from core.dao.system.system_settings_dao_impl import SystemSettingsDaoImpl

        self._registry[SystemSettingsDao] = SystemSettingsDaoImpl

    def register(self, interface: type, impl_factory: Callable[[], Any]) -> None:
        """Replace the implementation for an interface (used by tests and future backends)."""
        with self._lock:
            self._registry[interface] = impl_factory
            self._singletons.pop(interface, None)

    def get(self, interface: type[T]) -> T:
        with self._lock:
            if interface not in self._singletons:
                if interface not in self._registry:
                    raise KeyError(f"No DAO registered for {interface.__name__}")
                self._singletons[interface] = self._registry[interface]()
            return self._singletons[interface]


def get_dao(interface: type[T]) -> T:
    return ObjectsFactory().get(interface)
