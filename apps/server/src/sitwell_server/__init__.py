"""SitWell cloud sync server."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("sitwell-server")
except PackageNotFoundError:  # pragma: no cover - running from an uninstalled tree
    __version__ = "0.0.0"
