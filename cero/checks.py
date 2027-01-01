"""`check-models`: tests each filled slot before any real run."""
from __future__ import annotations

from dataclasses import replace

import yaml

from . import prompts
from .config import TIERS
from .energy import api_energy
from .gateway import Gateway
from .models.base import ModelError, RateLimited, TemporaryError, get_adapter


def say(text: str) -> None:
    print(text, flush=True)


def check_models(rt, log=say) -> dict:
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
            log(f"  asking     up to {cfg['requests']['timeout_s']} s per try, two tries")
            call = Gateway(cfg, rt.db, "fresh", max_retries=1,
                           on_wait=lambda why, s: log(f"  waiting    {why}, next try in {s:.0f} s")).call(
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


def find_large(rt, log=say, tries: int = 3, timeout_s: float = 60) -> list[dict]:
    """Tries each model in config/large_candidates.yaml a few times. Changes nothing."""
    cfg = rt.cfg
    slot = cfg.slots["large"]
    if slot.api_key_env and not cfg.api_key(slot):
        raise ModelError(f"No API key: set {slot.api_key_env} in .env.")
    found = []
    questions = ["What is the capital of France?", "Which planet is the largest?", "Who wrote Hamlet?"][:tries]
    log(f"Each model gets {len(questions)} short questions, at most {timeout_s:.0f} s each. It is dropped at the first failure.")
    for c in yaml.safe_load((cfg.root / "config/large_candidates.yaml").read_text(encoding="utf-8")):
        log(f"\n{c['model_id']}")
        params = {"temperature": 0, "max_tokens": cfg["answer"]["max_tokens"], "extra": c["extra"]}
        seconds, tokens, n_log, problem = [], [], [], None
        for q in questions:
            try:
                r = get_adapter(slot.provider).complete(replace(slot, model_id=c["model_id"]), cfg.api_key(slot),
                                                        prompts.answer(q, []), params, timeout_s)
            except RateLimited:
                problem = "HTTP 429, too many requests"
            except (ModelError, TemporaryError) as e:
                problem = str(e)
            else:
                problem = None if r.text else "no answer text"
            if problem:
                log(f"  FAILED     {problem}")
                break
            seconds.append(r.latency_s)
            tokens.append(r.output_tokens)
            n_log.append(len(r.logprobs or []))
            log(f"  reply      {r.text[:40]!r} in {r.latency_s:.1f} s, {r.output_tokens} tokens out, "
                f"logprobs {'yes' if r.logprobs else 'NONE'}")
        found.append({"model_id": c["model_id"], "ok": not problem and all(n_log), "seconds": seconds, "tokens": tokens})
    good = [f for f in found if f["ok"]]
    log("\n" + ("Usable for the large slot: " + ", ".join(
        f"{f['model_id']} ({sum(f['seconds']) / len(f['seconds']):.1f} s per answer)" for f in good)
        if good else "None of these is usable right now."))
    return found
