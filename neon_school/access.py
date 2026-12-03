"""Compatibility entry point; implementation is owned by NEON Core."""
import sys,runpy
from neon_core import access as implementation

sys.modules[__name__]=implementation
