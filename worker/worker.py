# worker/worker.py
import asyncio
import logging
import signal
from .queue_consumer import QueueConsumer
from .graceful_shutdown import stop_signal
from api.app.logging_config import configure_logging
from api.app.config import settings

# Prometheus exporter
from prometheus_client import start_http_server

logger = logging.getLogger(__name__)

WORKER_METRICS_PORT = 8001  # default port for worker metrics; configurable via env if desired

def install_signal_handlers():
    loop = asyncio.get_event_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, lambda: stop_signal.set())
        except NotImplementedError:
            # Windows does not support add_signal_handler for SIGTERM
            pass

async def start_worker():
    configure_logging(settings.LOG_LEVEL)
    logger.info("Starting worker process...")

    # Start Prometheus metrics HTTP server in a background thread.
    try:
        start_http_server(WORKER_METRICS_PORT)
        logger.info("Started worker metrics HTTP server on port %s", WORKER_METRICS_PORT)
    except Exception as exc:
        logger.exception("Failed to start worker metrics HTTP server: %s", exc)

    consumer = QueueConsumer()
    install_signal_handlers()

    try:
        await consumer.run_forever()
    finally:
        logger.info("Worker shutting down gracefully.")

if __name__ == "__main__":
    asyncio.run(start_worker())
