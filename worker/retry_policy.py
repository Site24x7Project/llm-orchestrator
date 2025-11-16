# worker/retry_policy.py
import math
import random
from typing import Union

def compute_retry_delay(retry_count: int, base: float = 1.0, cap: float = 60.0, jitter: float = 0.2) -> float:
    """
    Compute exponential backoff delay with optional jitter.

    - retry_count: 1 for first retry, 2 for second, etc.
    - base: base delay in seconds (default 1s) [POTENTIAL HALLUCINATION]
    - cap: maximum delay in seconds
    - jitter: fraction of randomness to add/subtract (0.2 = ±20%)

    Formula: min(cap, base * 2^(retry_count - 1)) with jitter.
    """
    if retry_count <= 0:
        retry_count = 1
    exp = base * (2 ** (retry_count - 1))
    delay = min(cap, exp)
    # apply jitter: +/- jitter fraction
    jitter_delta = delay * jitter
    delay_with_jitter = delay + random.uniform(-jitter_delta, jitter_delta)
    # ensure non-negative
    return max(0.0, delay_with_jitter)
