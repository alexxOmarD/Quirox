import re
from pathlib import Path

VITE_CONFIG = Path(__file__).resolve().parents[2] / "web" / "vite.config.ts"


def test_el_service_worker_no_intercepta_api() -> None:
    # Sin esta exclusión el service worker responde index.html al abrir /api/...
    # directamente (liga, PDF, archivo) y la persona ve la app en vez de la respuesta.
    config = VITE_CONFIG.read_text()

    assert re.search(r"navigateFallbackDenylist\s*:\s*\[[^\]]*\^\\/api\\/", config)
