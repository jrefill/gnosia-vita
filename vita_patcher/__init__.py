"""Gnosia -> PS Vita patcher: turns the player's own PC copy into a VPK."""
__version__ = "0.1.0"


class PatcherError(Exception):
    """Something the player can be told about."""


class Cancelled(PatcherError):
    pass
