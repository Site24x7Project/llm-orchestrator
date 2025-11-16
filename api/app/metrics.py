# api/app/metrics.py
from prometheus_client import Counter, Histogram, Gauge

# API metrics
api_job_enqueued_counter = Counter(
    "api_job_enqueued_total",
    "Total number of jobs enqueued via API",
)

api_job_enqueue_latency_seconds = Histogram(
    "api_job_enqueue_latency_seconds",
    "Latency for enqueue operation in seconds",
)

api_requests_total = Counter(
    "api_requests_total",
    "Total HTTP requests handled by API",
)

api_request_latency_seconds = Histogram(
    "api_request_latency_seconds",
    "HTTP request latency for API",
)

# Worker metrics (exposed by worker module as well)
worker_jobs_processed_total = Counter(
    "worker_jobs_processed_total",
    "Total number of job steps processed by worker"
)

worker_job_processing_seconds = Histogram(
    "worker_job_processing_seconds",
    "Worker processing time per step in seconds"
)

# Redis / Queue metrics
queue_length_gauge = Gauge(
    "redis_queue_length",
    "Current length of the workflow Redis queue"
)

dead_letter_queue_length_gauge = Gauge(
    "redis_dlq_length",
    "Current length of the dead-letter queue"
)
