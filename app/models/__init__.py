"""Cada módulo de este paquete se importa solo, así `Base.metadata` ve todas las tablas."""

import importlib
import pkgutil

for module in pkgutil.iter_modules(__path__):
    importlib.import_module(f"{__name__}.{module.name}")
