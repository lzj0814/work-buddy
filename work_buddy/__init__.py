"""work-buddy: Context bundle collector for PhD research scaffolding.

The package bootstrap also establishes conservative defaults for native
numerical runtimes.  This file is imported before any ``work_buddy.*`` module,
including every supported ``python -m work_buddy.<service>`` entry point, so it
is the one reliable place to configure OpenBLAS before NumPy initializes it.
"""

import os as _os

# Work Buddy's vector operations are request-sized and run in several separate
# long-lived Python processes.  Letting each NumPy import create the machine-wide
# OpenBLAS worker pool commits hundreds of MiB per process without a material
# scoring benefit.  ``setdefault`` is intentional: an operator benchmarking a
# different value remains authoritative.
_os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

_VERSION: str | None = None


def _resolve_version() -> str:
    """Read the installed distribution version on first use, not at import.

    ``importlib.metadata.version`` scans every ``sys.path`` entry for metadata;
    doing that on package import added ~100 ms to every CLI and service start
    even when nothing asked for the version.
    """
    global _VERSION
    if _VERSION is None:
        from importlib.metadata import PackageNotFoundError, version

        try:
            _VERSION = version("work-buddy")
        except PackageNotFoundError:  # source tree that was never installed
            _VERSION = "0.0.0"
    return _VERSION


def __getattr__(name: str) -> str:
    """PEP 562 lazy attribute: ``work_buddy.__version__`` / from-import."""
    if name == "__version__":
        return _resolve_version()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
