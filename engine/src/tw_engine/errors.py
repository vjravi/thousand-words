"""Engine exception types (public interface, re-exported from tw_engine)."""

from __future__ import annotations


class Cancelled(Exception):
    """Raised when should_cancel() returned True. Partial outputs have been removed."""


class EngineError(Exception):
    """An engine failure with a stable machine-readable ``code``.

    Codes (stable, the backend maps them to API error codes):
      weights_missing   a weights file listed in the manifest is absent
      weights_corrupt   a weights file fails its SHA-256 check
      assets_corrupt    a vendored engine asset (strip font) fails its SHA-256 check
      bad_style         unknown style_id
      bad_hash          message_hash is not 64 lowercase hex chars
      not_loaded        render_* called before load()
      render_failed     anything else inside the pipeline (message never contains user data)
    """

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(f"{code}: {message}" if message else code)
        self.code = code
