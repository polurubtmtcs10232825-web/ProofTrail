"""Limits used by the compositional capture and replay path."""
from contextvars import ContextVar

SOURCE_COUNT = 64
DECODED_BYTES = 8 * 1024 * 1024
ENCODED_BYTES = (DECODED_BYTES * 4 + 2) // 3 + SOURCE_COUNT * 4
EVENT_COUNT = 2000
GRAPH_BYTES = 16 * 1024 * 1024
EVENT_ALLOWANCE = ContextVar("event_allowance",default=None)


def check_record(count):
    allowance=EVENT_ALLOWANCE.get()
    if allowance is not None and count>allowance:
        raise ValueError("Cumulative event budget exceeded")


def check_sources(count,decoded,encoded):
    if count>SOURCE_COUNT or decoded>DECODED_BYTES or encoded>ENCODED_BYTES:
        raise ValueError("Cumulative source budget exceeded")
