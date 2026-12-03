"""Operations application; load the embedded Core dependency in source checkouts."""
import os,sys
from pathlib import Path
os.environ.setdefault('NEON_PRODUCT','neon_operations.product')
core=Path(__file__).resolve().parents[1]/'core'
if core.is_dir():sys.path.insert(0,str(core))
