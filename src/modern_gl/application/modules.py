"""The modules of the program, by name (D-new-module-registry).

The core and the shared code never name a module (D71): a module registers itself here
when its package loads — how its write object is made over a ledger, and its checks of
«Проверка книги» — and the shared code asks the registry what each module can do (build
its postings again, change a line's account). `PACKAGES` is the one list of the modules
in the program; it holds their packages by name, so nothing here imports a module, and a
company works with any of them left out (`tests/test_architecture.py`)."""

from __future__ import annotations

import importlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from modern_gl.application.ledger import Ledger
    from modern_gl.application.verification import CheckResult

    Check = Callable[[Ledger, int], CheckResult]

# a module's name as in `document_owners.module` → its package; the order is the order of
# the rebuild and of the modules' checks
PACKAGES = {
    "bank": "modern_gl.application.bank",
    "conversion": "modern_gl.application.conversion",
    "eqaime": "modern_gl.application.eqaime",
    "inventory": "modern_gl.application.inventory",
    "accountable": "modern_gl.application.accountable",
}


@dataclass(frozen=True)
class Module:
    """A registered module: `make` — its write object over a ledger (the same connection
    and author), `checks` — its checks of «Проверка книги» (D175)."""

    name: str
    make: Callable[[Ledger], object]
    checks: tuple[Check, ...] = ()


_REGISTERED: dict[str, Module] = {}


def register(module: Module) -> None:
    """Called by a module's package as it loads; a name not in `PACKAGES` is an error of
    the program, not of the data."""
    if module.name not in PACKAGES:
        raise ValueError(f"module {module.name!r} is not in modules.PACKAGES")
    _REGISTERED[module.name] = module


def load() -> None:
    """Every module's package; a package that is not installed is left out."""
    for package in PACKAGES.values():
        try:
            importlib.import_module(package)
        except ModuleNotFoundError as e:
            if e.name != package:
                raise  # the package is there and lacks something: a bug, not a choice


def registered() -> tuple[Module, ...]:
    """The loaded modules in the order of `PACKAGES`."""
    load()
    return tuple(_REGISTERED[name] for name in PACKAGES if name in _REGISTERED)


def make(ledger: Ledger, name: str) -> object:
    """A new write object of the module `name` over `ledger`."""
    load()
    if name not in _REGISTERED:
        raise LookupError(f"module {name!r} is not installed")
    return _REGISTERED[name].make(ledger)


def find(ledger: Ledger, name: str) -> object | None:
    """The write object of the module `name` over `ledger`; none when it is not installed
    (or the name is a part of a module, like `landed_cost` in `document_owners`)."""
    load()
    module = _REGISTERED.get(name)
    return module.make(ledger) if module else None
