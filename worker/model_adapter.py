# worker/model_adapter.py
import asyncio
import logging
import random
from typing import Dict

logger = logging.getLogger(__name__)

async def run_model_step(step_spec: Dict, input_data: Dict) -> Dict:
    """
    Mock model adapter.
    This simulates AI model behavior (summary, translation, rewrite, etc.)
    without calling paid APIs. Replace with actual model calls if needed.

    Supported types:
    - summarize
    - translate
    - echo
    """
    step_type = step_spec.get("type")
    params = step_spec.get("params", {})

    # Simulate compute delay
    await asyncio.sleep(random.uniform(0.1, 0.5))

    if step_type == "summarize":
        text = input_data.get("text", "")
        short = text[:100] + "..." if len(text) > 100 else text
        return {"text": f"(summary) {short}"}

    elif step_type == "translate":
        text = input_data.get("text", "")
        lang = params.get("to", "hi")  
        return {"text": f"(translated to {lang}) {text}"}

    elif step_type == "echo":
        return {"text": f"(echo) {input_data.get('text', '')}"}

    else:
        logger.warning("Unknown model step type %s", step_type)
        return {"text": input_data.get("text", "")}
