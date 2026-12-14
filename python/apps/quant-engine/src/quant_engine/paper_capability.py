"""Compatibility entry point for the internal-paper capability broker."""

from .local_capability import LocalCapabilityBroker as PaperCapabilityBroker

__all__ = ["PaperCapabilityBroker"]
