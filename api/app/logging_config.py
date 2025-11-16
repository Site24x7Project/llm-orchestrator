# api/app/logging_config.py
import logging
import sys
import json
from logging import LogRecord
from .config import settings
import time
import uuid

class JsonFormatter(logging.Formatter):
    def format(self, record: LogRecord) -> str:
        log_record = {
            "timestamp": int(time.time()),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        # include structured fields if present
        # `extra` fields in logging calls are merged into __dict__
        extra_fields = {k: v for k, v in record.__dict__.items() if k not in {"name","msg","args","levelname","levelno","pathname","filename","module","exc_info","exc_text","stack_info","lineno","funcName","created","msecs","relativeCreated","thread","threadName","processName","process"}}
        log_record.update(extra_fields)
        return json.dumps(log_record)

def configure_logging(level: str = None):
    lvl = getattr(logging, (level or settings.LOG_LEVEL).upper(), logging.INFO)
    root = logging.getLogger()
    root.setLevel(lvl)

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(lvl)
    formatter = JsonFormatter()
    handler.setFormatter(formatter)

    # Clear existing handlers to avoid duplicate logs in some environments
    if root.handlers:
        root.handlers = []
    root.addHandler(handler)

    # Quiet third-party libraries by default
    logging.getLogger("uvicorn.access").setLevel(logging.INFO)
    logging.getLogger("uvicorn.error").setLevel(logging.INFO)
