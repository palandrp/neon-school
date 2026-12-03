"""Compatibility entry point; implementation is owned by NEON Core."""
import sys,runpy
from neon_core import import_ui as implementation

sys.modules[__name__]=implementation
