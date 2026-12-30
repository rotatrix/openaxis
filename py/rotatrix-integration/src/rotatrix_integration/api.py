"""Public Python contract for Rotatrix integration managers (manager_api 1)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from logging import Logger
from typing import Literal, Protocol

@dataclass(frozen=True)
class ManagerContext:
    package_root: Path
    development: bool
    logger: Logger
    package_hash: str | None = None


@dataclass(frozen=True)
class Action:
    enabled: bool
    reason: str | None = None

@dataclass(frozen=True)
class Target:
    key: str
    label: str
    installation: Literal["absent", "installed", "development", "unknown"]
    installed_version: str | None
    install: Action
    uninstall: Action
    install_dev: Action
    destination: str | None = None
    open_path: Path | None = None
    manual_references: tuple[str, ...] = ()
    messages: tuple[str, ...] = ()
    help: tuple[str, ...] | None = None
    needs_reinstall: bool = False
    installed_package_hash: str | None = None

@dataclass(frozen=True)
class ScanResult:
    """Targets in preferred installation order; versioned applications newest first."""

    targets: tuple[Target, ...]
    messages: tuple[str, ...] = ()


@dataclass(frozen=True)
class AddedTarget:
    reference: str
    target: Target

@dataclass(frozen=True)
class OperationResult:
    messages: tuple[str, ...] = ()

class IntegrationError(Exception):
    """Expected failure; message is suitable for the user."""


class IntegrationManager(Protocol):
    def scan(self, manual_references: tuple[str, ...]) -> ScanResult:
        ...

    def install(self, target: Target) -> OperationResult:
        ...

    def uninstall(self, target: Target) -> OperationResult:
        ...

    # Optional capabilities: the kit base class provides the defaults below.
    def add_target(self, value: str) -> AddedTarget:
        raise IntegrationError("Manual targets are not supported.")

    def install_dev(self, target: Target) -> OperationResult:
        raise IntegrationError("Development links are not supported.")



class BaseIntegrationManager:
    def scan(self, manual_references: tuple[str, ...]) -> ScanResult:
        raise NotImplementedError

    def install(self, target: Target) -> OperationResult:
        raise NotImplementedError

    def uninstall(self, target: Target) -> OperationResult:
        raise NotImplementedError

    # Optional capabilities: the kit base class provides the defaults below.
    def add_target(self, value: str) -> AddedTarget:
        raise IntegrationError("Manual targets are not supported.")

    def install_dev(self, target: Target) -> OperationResult:
        raise IntegrationError("Development links are not supported.")
