"""Thousand Words local server + CLI (tw_server).

Privacy rule (G1): nothing in this package ever receives, logs or stores the raw message, except the
CLI hashing step, which reads it from stdin into memory only. The HTTP API accepts message_hash only.

Keep this module import-light: the render worker is started with the `spawn` method and imports
`tw_server.worker` before it has set the thread environment variables (ADR-0006 D4).
"""

__version__ = "0.1.0"
API_VERSION = "v0"
