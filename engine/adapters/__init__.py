"""Pluggable binary decompiler adapters package."""

from __future__ import annotations

# Import built-in adapters so they self-register into ADAPTER_REGISTRY.
from engine.adapters.base import (
    ADAPTER_REGISTRY,
    BinaryAdapter,
    decompile_directory,
    get_adapter,
    list_adapters,
    register_adapter,
)
from engine.adapters.course_binary import CourseBinaryAdapter
from engine.adapters.funnel_binary import FunnelBinaryAdapter
from engine.adapters.ops_binary import OpsBinaryAdapter
from engine.adapters.paper_binary import PaperBinaryAdapter
from engine.adapters.vertical_binary import VerticalBinaryAdapter

__all__ = [
    "ADAPTER_REGISTRY",
    "BinaryAdapter",
    "CourseBinaryAdapter",
    "FunnelBinaryAdapter",
    "OpsBinaryAdapter",
    "PaperBinaryAdapter",
    "VerticalBinaryAdapter",
    "decompile_directory",
    "get_adapter",
    "list_adapters",
    "register_adapter",
]
