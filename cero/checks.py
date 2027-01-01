"""`check-models`: tests each filled slot before any real run."""
from __future__ import annotations

from . import prompts
from .config import TIERS
from .energy import api_energy
from .gateway import Gateway
from .models.base import ModelError


def check_models(rt, log=print) -> dict:
    cfg = rt.cfg
    out, problems = {}, []
    for name, slot in cfg.slots.items():
        info = {"model_id": slot.model_id, "ok": False, "missing": slot.missing(), "warnings": []}
        out[name] = info
        log(f"\n[{name}]")
        if not slot.filled:
            note = " (optional: the large model will judge instead)" if name == "judge" else ""
            log(f"  no model configured{note}")
            if name != "judge":
                problems.append(f"{name}: no model configured")
            continue
        log(f"  model      {slot.model_id} at {slot.base_url}, runs on {slot.runs_on}")
        log(f"  parameters total {slot.params_total_b} B, active {slot.params_active_b} B, source: {slot.params_source}")
        try:
            call = Gateway(cfg, rt.db, "fresh").call(
                name, prompts.answer("What is the capital of France?", []), "check", cfg["answer"]["max_tokens"])
        except ModelError as e:
            log(f"  FAILED     {e}")
            problems.append(f"{name}: {e}")
            continue
        n_log = len(call.logprobs or [])
        log(f"  reply      {call.text[:60]!r} in {call.latency_s:.2f} s, {call.input_tokens} tokens in, {call.output_tokens} out")
        log(f"  logprobs   {'yes, ' + str(n_log) + ' tokens' if n_log else 'NONE'}")
        if not n_log and name != "judge":
            problems.append(f"{name}: returns no log-probabilities")
        if n_log and call.output_tokens > n_log + 3:
            info["warnings"].append(f"{call.output_tokens} output tokens but only {n_log} answer tokens: hidden reasoning "
                                    "is probably on. It counts as output energy. Turn it off through generation.extra if "
                                    "the model allows that")
        if not call.text:
            problems.append(f"{name}: the reply had no answer text. If the model thinks first, raise max_tokens in "
                            "generation.extra")
        if slot.runs_on == "api":
            e10, e150 = api_energy(cfg, slot, 10), api_energy(cfg, slot, 150)
            if e10:
                info["wh_10"], info["wh_150"] = e10["api_wh"], e150["api_wh"]
                log(f"  estimated  {e10['api_wh']:.5f} Wh for 10 tokens, {e150['api_wh']:.5f} Wh for 150 tokens")
        else:
            log("  energy     runs on this machine: run `python -m cero measure-local`")
        if not slot.has_price:
            info["warnings"].append("no reference price, so the router's cost weight becomes 0")
        problems += [f"{name}: missing {m}" for m in info["missing"]]
        for w in info["warnings"]:
            log(f"  warning    {w}")
        info["ok"] = not info["missing"] and bool(n_log) and bool(call.text)
    if len({cfg.slots[t].runs_on for t in TIERS if cfg.slots[t].filled}) > 1:
        problems.append("the three tiers do not all run the same way (api or local), so their energy is not comparable")
    est = [out[t].get("wh_150") for t in TIERS]
    if all(est):
        log(f"\nEnergy steps for a 150-token answer: medium is {est[1] / est[0]:.1f}x small, large is {est[2] / est[1]:.1f}x medium")
        if min(est[1] / est[0], est[2] / est[1]) < 1.5:
            problems.append("two neighbouring tiers have similar estimated energy (less than 1.5x apart), so routing "
                            "between them saves little")
    log("\n" + ("All three slots are ready." if not problems else "Still to fix:\n" + "\n".join(f"  - {p}" for p in problems)))
    return {"slots": out, "problems": problems}
