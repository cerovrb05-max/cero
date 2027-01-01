"""Energy and carbon. Two kinds that are never merged:
  local  - CodeCarbon, measured in batches per pipeline stage on this machine
  API    - EcoLogits estimate from output tokens and model size
Method and assumptions: docs/energy_method.md
"""
from __future__ import annotations

import platform
import time
from functools import lru_cache

from ecologits.electricity_mix_repository import electricity_mixes
from ecologits.impacts.llm import compute_llm_impacts
from ecologits.utils.range_value import RangeValue

from .config import Config, Slot, digest
from .db import DB, now

# CodeCarbon 3.3.3 CPU modes that read hardware energy counters (external/hardware.py). Everything else, such as
# "cpu_load" and "constant", is an estimate from the processor's rated power.
COUNTER_BACKENDS = {"intel_rapl", "windows_emi", "intel_power_gadget"}
MEASURED, ESTIMATED = "measured (hardware counters)", "estimated from CPU load"


def cpu_label(backend: str) -> str:
    return MEASURED if backend in COUNTER_BACKENDS else ESTIMATED


def _range(v) -> tuple[float, float, float]:
    if isinstance(v, RangeValue):
        return (v.min + v.max) / 2, v.min, v.max
    return float(v), float(v), float(v)


@lru_cache(maxsize=100_000)
def _api(active: float, total: float, output_tokens: int, zone: str, gco2_per_kwh: float, pue: float):
    mix = electricity_mixes.find_electricity_mix(zone=zone)
    if mix is None:
        raise ValueError(f"EcoLogits has no electricity mix for zone {zone!r}")
    # request_latency is left out on purpose: noisy shared servers must not change the energy estimate.
    # The water inputs do not affect energy or carbon, and CERO does not report water.
    r = compute_llm_impacts(
        model_active_parameter_count=active, model_total_parameter_count=total, output_token_count=output_tokens,
        if_electricity_mix_adpe=mix.adpe, if_electricity_mix_pe=mix.pe, if_electricity_mix_gwp=gco2_per_kwh / 1000,
        if_electricity_mix_wue=mix.wue, datacenter_pue=pue, datacenter_wue=0.0)
    wh, lo, hi = _range(r.energy.value)
    return {"api_wh": wh * 1000, "api_wh_min": lo * 1000, "api_wh_max": hi * 1000,
            "api_gco2": _range(r.usage.gwp.value)[0] * 1000,
            "api_embodied_gco2": _range(r.embodied.gwp.value)[0] * 1000}


def api_energy(cfg: Config, slot: Slot, output_tokens: int) -> dict | None:
    """Estimated energy and carbon of one hosted call, or None if the slot lacks parameter counts."""
    if not (slot.params_active_b and slot.params_total_b):
        return None
    g = cfg["energy"]["api_grid"]
    return dict(_api(float(slot.params_active_b), float(slot.params_total_b), int(output_tokens),
                     g["zone"], g["gco2_per_kwh"], cfg["energy"]["pue"]))


def local_gco2(cfg: Config, wh: float | None) -> float | None:
    return None if wh is None else wh / 1000 * cfg["energy"]["local_grid"]["gco2_per_kwh"]


def machine_id() -> str:
    """Anonymous id for this computer, so energy from one machine is never shown as another's."""
    return digest([platform.node(), platform.system(), platform.machine(), platform.processor()])


def cpu_backend(tracker) -> str:
    from codecarbon.external.hardware import CPU
    return next((str(h._mode) for h in tracker._hardware if isinstance(h, CPU)), "none")


def measure_stage(cfg: Config, db: DB, stage: str, fn, unit: str = "query") -> dict:
    """Repeats fn (which returns how many units it processed) long enough for several CodeCarbon samples."""
    from codecarbon import OfflineEmissionsTracker
    from codecarbon import __version__ as cc_version

    e = cfg["energy"]
    fn()  # warm up, so model loading and first-call costs are not counted
    tracker = OfflineEmissionsTracker(
        country_iso_code=e["local_grid"]["zone"], measure_power_secs=e["sample_seconds"], tracking_mode="machine",
        output_methods=[], log_level="error", allow_multiple_runs=True)
    tracker.start()
    count, t0 = 0, time.perf_counter()
    try:
        while time.perf_counter() - t0 < e["stage_seconds"]:
            count += fn()
        duration = time.perf_counter() - t0
    finally:
        tracker.stop()
    d = tracker.final_emissions_data
    backend = cpu_backend(tracker)
    total_wh = d.energy_consumed * 1000
    row = {
        "created_at": now(), "machine": machine_id(), "stage": stage, "unit": unit, "count": count,
        "duration_s": duration, "cpu_wh": d.cpu_energy * 1000, "gpu_wh": d.gpu_energy * 1000,
        "ram_wh": d.ram_energy * 1000, "wh_per_unit": total_wh / count, "s_per_unit": duration / count,
        "cpu_backend": backend, "cpu_label": cpu_label(backend), "cpu_model": d.cpu_model, "os": d.os,
        "codecarbon_version": cc_version}
    db.insert("local_energy", row)
    return row


class LocalProfile:
    """Latest per-stage batch averages for this machine."""

    def __init__(self, db: DB, machine: str | None = None):
        rows = db.rows("SELECT * FROM local_energy WHERE machine = ? ORDER BY id", (machine or machine_id(),))
        self.stages = {r["stage"]: r for r in rows}

    def label(self) -> str:
        if not self.stages:
            return "not measured on this machine yet"
        labels = {r["cpu_label"] for r in self.stages.values()}
        cpu = MEASURED if labels == {MEASURED} else ESTIMATED
        # CodeCarbon adds the graphics card whenever it can read one, even if the stage runs on the CPU.
        gpu = ", graphics card included" if any(r["gpu_wh"] for r in self.stages.values()) else ""
        return f"CPU {cpu}, RAM estimated{gpu}; batch average per query"

    def total(self, stages: list[str]) -> tuple[float | None, float | None]:
        """(Wh, seconds) for the stages one query used. None if any of them has not been measured."""
        if any(s not in self.stages for s in stages):
            return None, None
        return (sum(self.stages[s]["wh_per_unit"] for s in stages), sum(self.stages[s]["s_per_unit"] for s in stages))
