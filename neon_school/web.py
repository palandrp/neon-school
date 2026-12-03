"""Compatibility entry point; implementation is owned by NEON Core."""
import sys,runpy
from neon_core import web as implementation

if __name__=="__main__": implementation.main()
else: sys.modules[__name__]=implementation
