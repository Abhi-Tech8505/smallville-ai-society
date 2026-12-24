"""Compatibility alias for the injectable authoritative world contract."""
try:
    from .world.interface import WorldInterface
except ImportError:
    from world.interface import WorldInterface

World = WorldInterface
