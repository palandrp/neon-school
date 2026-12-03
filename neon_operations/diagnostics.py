"""Compatibility entry point; implementation is owned by NEON Core."""
import sys,runpy
from neon_core import diagnostics as implementation

sys.modules[__name__]=implementation
