# worker/graceful_shutdown.py
import asyncio

"""
Shared graceful shutdown primitive.

Other modules import `stop_signal` and check `stop_signal.is_set()` to stop loops.
Worker process will set `stop_signal.set()` on SIGINT/SIGTERM.
"""

stop_signal: asyncio.Event = asyncio.Event()
