# tests/unit/test_model_adapter.py
import pytest
import asyncio
from worker.model_adapter import run_model_step

@pytest.mark.asyncio
async def test_run_model_step_summarize():
    spec = {"type": "summarize", "params": {}}
    inp = {"text": "a" * 200}
    out = await run_model_step(spec, inp)
    assert isinstance(out, dict)
    assert "text" in out
    assert "(summary)" in out["text"]

@pytest.mark.asyncio
async def test_run_model_step_translate():
    spec = {"type": "translate", "params": {"to": "hi"}}
    inp = {"text": "hello"}
    out = await run_model_step(spec, inp)
    assert isinstance(out, dict)
    assert "text" in out
    assert "translated to" in out["text"] or "(translated" in out["text"]

@pytest.mark.asyncio
async def test_run_model_step_echo_and_unknown():
    spec_echo = {"type": "echo", "params": {}}
    inp = {"text": "echo this"}
    out_echo = await run_model_step(spec_echo, inp)
    assert "(echo)" in out_echo["text"]

    spec_unknown = {"type": "something_else", "params": {}}
    out_unknown = await run_model_step(spec_unknown, inp)
    assert isinstance(out_unknown, dict)
    assert "text" in out_unknown
