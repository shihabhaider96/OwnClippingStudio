"""Can speech to text use the graphics card? `python -m app.infrastructure.cuda_check`.

Runs in its own process, because loading CUDA takes memory that is only given back when the
process ends, and a broken library must not take the app down. Prints one JSON line:
`{"missing": [...], "compute_types": [...]}`.
"""

from __future__ import annotations

import ctypes
import json
import sys

from app.infrastructure.cuda_libraries import (
    REQUIRED,
    add_to_search_path,
    find_library,
    library_folders,
)


def check() -> dict[str, list[str]]:
    """Load every needed library, then ask CTranslate2 what the card can do."""
    folders = library_folders()
    missing = [name for name in REQUIRED if find_library(name, folders) is None]
    if missing:
        return {"missing": missing, "compute_types": []}
    add_to_search_path()
    if sys.platform == "win32":
        for name in REQUIRED:
            # Raises OSError when the library or something it needs cannot be loaded.
            ctypes.WinDLL(str(find_library(name, folders)))
    import ctranslate2

    if ctranslate2.get_cuda_device_count() < 1:
        return {"missing": [], "compute_types": []}
    return {"missing": [], "compute_types": sorted(ctranslate2.get_supported_compute_types("cuda"))}


def main() -> int:
    """Print the result."""
    print(json.dumps(check()), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
