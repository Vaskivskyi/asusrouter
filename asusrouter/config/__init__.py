"""Configuration module for AsusRouter."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from datetime import datetime
from enum import StrEnum
import logging
import threading
from typing import Any

from asusrouter.tools.converters.raw import (
    raw_to_bool,
    raw_to_datetime,
    raw_to_int,
)
from asusrouter.tools.security import ARSecurityLevel

_LOGGER = logging.getLogger(__name__)

# Sentinel for distinguishing "missing" from a stored None value.
_MISSING = object()


class ARConfigKeyBase(StrEnum):
    """Base configuration key class."""


class ARConfigKey(ARConfigKeyBase):
    """Configuration keys for AsusRouter."""

    # Seed boot time; when set it anchors the first stabilization
    BOOTTIME = "boottime"
    # How many log entries are kept across reads
    LOG_HISTORY_LIMIT = "log_history_limit"
    # Data dump sensitive-data warning shown once per session
    NOTIFIED_DUMP = "notified_dump"
    # Optimistic temperature warning shown once per session
    NOTIFIED_OPTIMISTIC_TEMPERATURE = "notified_optimistic_temperature"
    # Probe report redaction warning shown once per session
    NOTIFIED_PROBE = "notified_probe"
    # Optimistic temperature
    OPTIMISTIC_TEMPERATURE = "optimistic_temperature"
    # Security level applied to data exposed to consumers
    SECURITY_LEVEL_DATA = "security_level_data"
    # Security level applied to logged data
    SECURITY_LEVEL_LOG = "security_level_log"


CONFIG_DEFAULT_BOOL: bool = False
CONFIG_DEFAULT_INT: int = 0
CONFIG_DEFAULT_ALREADY_NOTIFIED: bool = False
CONFIG_DEFAULT_LOG_HISTORY: int = 50000


def safe_bool_config(value: Any) -> bool:
    """Convert a value to a boolean, defaulting to CONFIG_DEFAULT_BOOL."""

    config_value: bool | None = raw_to_bool(value)

    if config_value is None:
        return CONFIG_DEFAULT_BOOL

    return config_value


def safe_int_config(value: Any) -> int:
    """Convert a value to an integer, defaulting to CONFIG_DEFAULT_INT."""

    config_value: int | None = raw_to_int(value)

    if config_value is None:
        return CONFIG_DEFAULT_INT

    return config_value


def safe_datetime_config(value: Any) -> datetime | None:
    """Convert a value to a datetime (or parse a string), else None."""

    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        return raw_to_datetime(value)
    return None


def safe_boottime_config(value: Any) -> datetime | None:
    """Convert a value to an aware boot time, else None."""

    config_value = safe_datetime_config(value)

    if config_value is not None and config_value.tzinfo is None:
        _LOGGER.warning(
            "Ignoring the seeded boot time: it carries no timezone, "
            "and the device reports its own with one"
        )
        return None

    return config_value


CONFIG_DEFAULT: dict[ARConfigKey, Any] = {
    # If set, the temperature will be automatically adjusted
    # to fit the expected range
    ARConfigKey.OPTIMISTIC_TEMPERATURE: CONFIG_DEFAULT_BOOL,
    ARConfigKey.NOTIFIED_OPTIMISTIC_TEMPERATURE: (
        CONFIG_DEFAULT_ALREADY_NOTIFIED
    ),
    # If set, this boot time anchors the first stabilization on connect
    ARConfigKey.BOOTTIME: None,
    ARConfigKey.NOTIFIED_DUMP: CONFIG_DEFAULT_ALREADY_NOTIFIED,
    ARConfigKey.NOTIFIED_PROBE: CONFIG_DEFAULT_ALREADY_NOTIFIED,
    # Log entries kept across reads; 0 keeps everything
    ARConfigKey.LOG_HISTORY_LIMIT: CONFIG_DEFAULT_LOG_HISTORY,
    # Logs sanitize sensitive data by default
    ARConfigKey.SECURITY_LEVEL_LOG: ARSecurityLevel.SANITIZED,
    # Data exposes reasonably-sensitive values (MAC, IP) but not secrets
    ARConfigKey.SECURITY_LEVEL_DATA: ARSecurityLevel.REASONABLE,
}

TYPES_DEFAULT: dict[ARConfigKey, Callable[[Any], Any]] = {
    # Optimistic temperature
    ARConfigKey.OPTIMISTIC_TEMPERATURE: safe_bool_config,
    ARConfigKey.NOTIFIED_OPTIMISTIC_TEMPERATURE: safe_bool_config,
    # Seed boot time
    ARConfigKey.BOOTTIME: safe_boottime_config,
    # Data dump notification flag
    ARConfigKey.NOTIFIED_DUMP: safe_bool_config,
    # Probe report notification flag
    ARConfigKey.NOTIFIED_PROBE: safe_bool_config,
    ARConfigKey.LOG_HISTORY_LIMIT: safe_int_config,
    # Security levels
    ARConfigKey.SECURITY_LEVEL_LOG: ARSecurityLevel.from_value,
    ARConfigKey.SECURITY_LEVEL_DATA: ARSecurityLevel.from_value,
}


class ARConfigBase:
    """Base class for configuration options."""

    def __init__(self) -> None:
        """Initialize the base configuration."""

        self._lock = threading.Lock()
        self._options: dict[ARConfigKeyBase, Any] = {}
        self._types: dict[ARConfigKeyBase, Callable[[Any], Any]] = {}

    def set(self, key: ARConfigKeyBase, value: Any) -> None:
        """Set the configuration option."""

        if not isinstance(key, ARConfigKeyBase):
            raise KeyError(
                f"Unknown configuration option: {key}. "
                "Register it before setting."
            )
        with self._lock:
            if key not in self._options:
                raise KeyError(
                    f"Unknown configuration option: {key}. "
                    "Register it before setting."
                )
            converter: Callable[[Any], Any] = self._types.get(
                key, safe_bool_config
            )
            self._options[key] = converter(value)

    def get(self, key: ARConfigKeyBase) -> Any:
        """Get the configuration option."""

        if not isinstance(key, ARConfigKeyBase):
            raise KeyError(f"Unknown configuration option: {key}")
        with self._lock:
            try:
                return self._options[key]
            except KeyError:
                raise KeyError(
                    f"Unknown configuration option: {key}"
                ) from None

    def keys(self) -> list[ARConfigKeyBase]:
        """Get the list of configuration keys."""

        with self._lock:
            return list(self._options.keys())

    def list(self) -> list[tuple[ARConfigKeyBase, Any]]:
        """List all configuration options."""

        with self._lock:
            return list(self._options.items())

    def reset(self) -> None:
        """Reset all configuration options to their default values."""

        with self._lock:
            self._options = {}
            self._types = {}

    def _load_defaults(
        self,
        keys: Iterable[ARConfigKeyBase],
        defaults: Mapping[Any, Any],
        types: Mapping[Any, Callable[[Any], Any]],
        overrides: Mapping[Any, Any] | None,
    ) -> None:
        """Set every key from the defaults merged with the overrides."""

        values = {**defaults, **(overrides or {})}
        with self._lock:
            for key in keys:
                converter: Callable[[Any], Any] = types.get(
                    key, safe_bool_config
                )
                self._types[key] = converter
                self._options[key] = converter(values.get(key))

    def register(
        self,
        key: ARConfigKeyBase,
        converter: Callable[[Any], Any] | None = None,
    ) -> None:
        """Register a custom converter for a config key."""

        if not isinstance(key, ARConfigKeyBase):
            raise KeyError(f"Unknown configuration key: {key}")

        if not converter:
            converter = safe_bool_config

        with self._lock:
            self._types[key] = converter
            self._options[key] = converter(None)

    def notify_once(self, key: ARConfigKeyBase) -> bool:
        """Set a notification flag; True only the first time."""

        with self._lock:
            if self._options.get(key):
                return False
            self._types.setdefault(key, safe_bool_config)
            self._options[key] = True
            return True

    def __contains__(self, key: ARConfigKeyBase) -> bool:
        """Check if a configuration key exists."""

        with self._lock:
            return key in self._options

    @property
    def types(self) -> dict[ARConfigKeyBase, Callable[[Any], Any]]:
        """Get the dictionary of configuration types."""

        with self._lock:
            return self._types.copy()


class ARGlobalConfig(ARConfigBase):
    """Configuration class for AsusRouter."""

    def __init__(
        self,
        defaults: dict[ARConfigKey, Any] | None = None,
    ) -> None:
        """Initialize the configuration."""

        super().__init__()
        self.reset(defaults)

    def reset(
        self,
        defaults: dict[ARConfigKey, Any] | None = None,
    ) -> None:
        """Reset all configuration options."""

        super().reset()
        self._load_defaults(
            ARConfigKey, CONFIG_DEFAULT, TYPES_DEFAULT, defaults
        )


ARConfig: ARGlobalConfig = ARGlobalConfig()


def _default_converter(key: ARConfigKey) -> Callable[[Any], Any]:
    """Get the default converter of a built-in key."""

    return TYPES_DEFAULT.get(key, safe_bool_config)


class ARInstanceConfig(ARConfigBase):
    """Configuration class for AsusRouter instances.

    These configurations are used to overwrite the global configuration.
    If the search key is present in the instance configuration, AR will
    use it when needed.
    """

    def __init__(self, defaults: dict[ARConfigKey, Any] | None = None) -> None:
        """Initialize the instance configuration."""

        super().__init__()
        self.reset(defaults)

    def reset(self, defaults: dict[ARConfigKey, Any] | None = None) -> None:
        """Reset all configuration options using the provided defaults.

        This method removes all the existing configuration options
        and converters. The new defaults will be checked to have a valid
        type converter. If a converter is found, the value will be written
        after the conversion.

        Any key with an unknown default converter will be considered a boolean.
        For any custom converter, it must be registered separately using
        the `register` method after initialization of the key.
        """

        super().reset()

        with self._lock:
            defaults = defaults or {}
            for key, value in defaults.items():
                # Make sure, this is a valid key
                if key in ARConfigKey:
                    # Save the converter
                    converter = _default_converter(key)
                    self._types[key] = converter

                    # Safe apply the value
                    self._options[key] = converter(value)

    def set(self, key: ARConfigKeyBase, value: Any) -> None:
        """Set the configuration option of the instance.

        A built-in key not set yet uses its default converter.
        """

        if isinstance(key, ARConfigKey):
            with self._lock:
                converter = self._types.setdefault(
                    key, _default_converter(key)
                )
                self._options[key] = converter(value)
            return

        super().set(key, value)

    def get(self, key: ARConfigKeyBase) -> Any:
        """Get configuration option of the instance.

        This method falls back to global ARConfig if not present.
        """

        # Prefer instance option, otherwise consult global config.
        # Single lookup via sentinel — a stored None must not fall through.
        with self._lock:
            value = self._options.get(key, _MISSING)

        if value is not _MISSING:
            return value

        # Defer to global configuration
        return ARConfig.get(key)

    def remove(self, key: ARConfigKeyBase) -> None:
        """Remove configuration option of the instance."""

        with self._lock:
            if key in self._options:
                self._options.pop(key, None)
                self._types.pop(key, None)
