"""
Per-client run profiles for notebooks and scripts.

Each module in this package exports a ``profile`` (``ClientProfile``).
The playbook loads everything with one line::

    from clients import load_client
    client = load_client("simulated")   # or "subway"

``src/config.py`` stays generic (``ClientConfig`` only). Client-specific
events, V0 floors, and data paths live here — not in the engine.
"""

from __future__ import annotations

import importlib
from typing import List

from .profile import ClientProfile

__all__ = ["ClientProfile", "load_client", "list_clients"]


def load_client(name: str) -> ClientProfile:
    """Load a registered client profile by short name (e.g. ``'subway'``, ``'simulated'``)."""
    try:
        mod = importlib.import_module(f"clients.{name}")
    except ModuleNotFoundError as exc:
        available = ", ".join(list_clients()) or "(none)"
        raise ValueError(
            f"Unknown client {name!r}. Available: {available}. "
            f"Add clients/{name}.py exporting a ``profile`` object."
        ) from exc
    if not hasattr(mod, "profile"):
        raise ValueError(f"clients/{name}.py must export a ``profile`` ClientProfile.")
    return mod.profile


def list_clients() -> List[str]:
    """Return sorted names of client modules (excluding ``profile``)."""
    import pkgutil

    return sorted(
        m.name
        for m in pkgutil.iter_modules(__path__)
        if m.name != "profile"
    )
