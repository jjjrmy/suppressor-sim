"""The machines runs use on Modal, and what they cost."""

GPUS = {"h100": "H100", "a100": "A100-80GB", "cpu": None}
CPU_CORES = {"h100": 4, "a100": 4, "cpu": 8}
MEMORY_GIB = 32
# Dollars per hour, modal.com/pricing, on this day.
PRICES_FROM = "2026-12-24"
GPU_RATE = {"h100": 4.291, "a100": 2.689, "cpu": 0.0}
CORE_RATE, GIB_RATE = 0.0472, 0.00799


def rate(gpu: str) -> float:
    return GPU_RATE[gpu] + CPU_CORES[gpu] * CORE_RATE + MEMORY_GIB * GIB_RATE


def cost(gpu: str, seconds: float) -> float:
    return rate(gpu) * seconds / 3600
