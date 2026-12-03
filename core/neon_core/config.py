"""Load a trusted product manifest from deployment configuration, not HTTP input."""
import importlib, os, re
from . import API_VERSION
from functools import lru_cache
PRODUCT=importlib.import_module(os.getenv('NEON_PRODUCT','neon_core.default_product'))
if PRODUCT.REQUIRES_CORE_API != API_VERSION:
    raise RuntimeError('Incompatible NEON Core API version.')
if 'admin' not in PRODUCT.ROLES or any(not re.fullmatch(r'[a-z][a-z0-9_]*',role) for role in PRODUCT.ROLES):
    raise RuntimeError('Invalid product role configuration.')
if set(PRODUCT.ROLES)!=set(PRODUCT.WRITE):
    raise RuntimeError('Product must define writes for every role.')
if set(PRODUCT.STATIC_ASSETS) & {'/','/core.js','/ui-defaults.js','/guide.js','/diagnostics.js','/style.css','/favicon.svg'}:
    raise RuntimeError('Product assets cannot replace shared assets.')
@lru_cache(maxsize=1)
def adapter(): return importlib.import_module(PRODUCT.ADAPTER) if PRODUCT.ADAPTER else None
@lru_cache(maxsize=1)
def etl(): return importlib.import_module(PRODUCT.ETL) if PRODUCT.ETL else None
