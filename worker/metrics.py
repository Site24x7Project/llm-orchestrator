# worker/metrics.py
from prometheus_client import Counter, Histogram, Gauge, start_http_server

# Metrics names expected by queue_consumer.py
worker_jobs_processed_total = Counter(
    "llmo_worker_jobs_processed_total",
    "Total number of worker jobs processed"
)

worker_job_processing_seconds = Histogram(
    "llmo_worker_job_processing_seconds",
    "Worker job processing duration seconds"
)

queue_length_gauge = Gauge(
    "llmo_queue_length",
    "Length of the main processing queue"
)

dead_letter_queue_length_gauge = Gauge(
    "llmo_dead_letter_queue_length",
    "Length of the dead-letter queue"
)

# Optional: other useful metrics kept (not required by imports but useful)
step_duration = Histogram("llmo_step_duration_seconds", "Step duration seconds", ["step_type"])
tokens_estimated = Counter("llmo_tokens_estimated_total", "Estimated tokens used")
worker_exceptions = Counter("llmo_worker_exceptions_total", "Worker exceptions")
job_count = Gauge("llmo_job_count", "Jobs by status", ["status"])

def start_metrics_server(port: int = 9100):
    """Start a Prometheus HTTP metrics endpoint for the worker."""
    start_http_server(port)
