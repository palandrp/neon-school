"""Compatibility entry point for existing deployments."""
import sys
from neon_core import publication as implementation
if __name__=="__main__":implementation.entrypoint()
else:sys.modules[__name__]=implementation
