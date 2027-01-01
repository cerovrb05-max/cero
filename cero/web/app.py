"""The website. Server-rendered pages plus one streaming endpoint that runs the real pipeline."""
from __future__ import annotations

import csv
import io
import json
import logging
import queue
import random
import re
import threading
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup
from pydantic import BaseModel, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .. import data
from ..config import TIERS
from ..energy import LocalProfile
from ..models.base import ModelError
from ..pipeline import STRATEGIES
from ..runtime import Runtime

HERE = Path(__file__).parent
log = logging.getLogger("cero.web")
DATASETS = {"hotpot": "HotpotQA (Wikipedia paragraphs)", "msmarco": "MS MARCO (web passages)"}
STRATEGY_NAMES = {"large_only": "Large only", "medium_only": "Medium only", "small_only": "Small only",
                  "static_routing": "Static routing", "cero": "CERO", "cero_always_retrieve": "CERO, always retrieve"}
PAGE_SIZE = 25
LOG_COLUMNS = ["id", "created_at", "source", "strategy", "dataset", "qid", "query", "answer", "status", "complexity",
               "retrieval_dependence", "classifier", "retrieved", "hyde", "hyde_reason", "tier_first", "tier_final",
               "escalations", "confidence", "em", "f1", "relevance", "latency_s", "ref_cost", "actual_cost", "local_wh",
               "local_label", "api_wh", "api_wh_min", "api_wh_max", "local_gco2", "api_gco2", "api_embodied_gco2"]


class Ask(BaseModel):
    query: str
    dataset: Literal["hotpot", "msmarco"] = "hotpot"

    @field_validator("query")
    @classmethod
    def not_empty(cls, v: str) -> str:
        v = " ".join(v.split())
        if not 1 <= len(v) <= 1000:
            raise ValueError("Write a question of up to 1000 characters.")
        return v


def sig(v, digits: int = 3) -> str:
    if v is None:
        return "–"
    v += 0.0  # turns -0.0 into 0.0
    return f"{v:.{digits}g}" if abs(v) < 1000 else f"{v:,.0f}"


def mwh(v) -> str:
    return "not available" if v is None else f"{sig(v * 1000)} mWh"


def ci(v, scale: float = 1.0, digits: int = 3) -> str:
    if v is None:
        return "–"
    mean, lo, hi = (f"{v[k] * scale:.{digits}f}" for k in ("mean", "lo", "hi"))
    return Markup(f'{mean}<span class="ci">{lo} to {hi}</span>')


def public_error(e: Exception) -> str:
    """Provider replies can contain account details, so only the status code reaches the browser."""
    return re.sub(r"(HTTP \d+):.*", r"\1", str(e), flags=re.S)


def create_app(rt: Runtime | None = None) -> FastAPI:
    rt = rt or Runtime()
    cfg = rt.cfg
    app = FastAPI(title="CERO", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    templates = Jinja2Templates(directory=HERE / "templates")
    templates.env.policies["json.dumps_kwargs"] = {"sort_keys": False}  # keep strategies and tiers in their own order
    templates.env.filters.update(sig=sig, mwh=mwh, ci=ci)

    @app.middleware("http")
    async def headers(request: Request, call_next):
        r = await call_next(request)
        r.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'"
        r.headers["X-Content-Type-Options"] = "nosniff"
        return r

    def page(request: Request, name: str, active: str, **ctx) -> HTMLResponse:
        missing = [t for t in TIERS if not cfg.slots[t].filled]
        no_key = sorted({cfg.slots[t].api_key_env for t in TIERS if cfg.slots[t].filled and cfg.slots[t].runs_on == "api"
                         and cfg.slots[t].api_key_env and not cfg.api_key(cfg.slots[t])})
        return templates.TemplateResponse(request, name, {
            "active": active, "missing": missing, "no_key": no_key, "datasets": DATASETS, "strategy_names": STRATEGY_NAMES, "cfg": cfg, **ctx})

    @app.get("/", response_class=HTMLResponse)
    def ask_page(request: Request):
        ready = {d: any((cfg.root / "data/index").glob(f"{d}-*.npy")) for d in DATASETS}
        return page(request, "ask.html", "ask", ready=ready)

    @app.get("/api/sample")
    def sample(dataset: Literal["hotpot", "msmarco"] = "hotpot"):
        try:
            return {"query": random.choice(data.queries(cfg, dataset, "dev"))["query"]}
        except FileNotFoundError as e:
            raise HTTPException(404, str(e)) from e

    @app.post("/api/ask")
    def ask(body: Ask):
        events: queue.Queue = queue.Queue()

        def work():
            try:
                events.put({"step": "started"})
                pipe = rt.pipeline(body.dataset, "live", on_wait=lambda why, s: events.put(
                    {"step": "waiting", "reason": why, "seconds": round(s, 1)}))
                pipe.run(body.query, STRATEGIES["cero"], on_event=events.put)
            except (ModelError, FileNotFoundError) as e:
                events.put({"step": "error", "message": public_error(e)})
            except Exception:
                log.exception("ask failed")
                events.put({"step": "error", "message": "Something went wrong. The details are in the server window."})
            finally:
                events.put(None)

        threading.Thread(target=work, daemon=True).start()

        def stream():
            while (e := events.get()) is not None:
                yield json.dumps(e, ensure_ascii=False) + "\n"
        return StreamingResponse(stream(), media_type="application/x-ndjson")

    # ---------- query log ----------
    def log_filter(q: str, status: str, tier: str, source: str) -> tuple[str, list]:
        where, args = ["1=1"], []
        if q:
            where.append("(query LIKE ? ESCAPE '\\' OR answer LIKE ? ESCAPE '\\')")
            args += ["%" + re.sub(r"([\\%_])", r"\\\1", q) + "%"] * 2
        for col, val in (("status", status), ("tier_final", tier)):
            if val:
                where.append(f"{col} = ?")
                args.append(val)
        if source:
            where.append("source LIKE ?")
            args.append(source + "%")
        return " AND ".join(where), args

    @app.get("/log", response_class=HTMLResponse)
    def log_page(request: Request, q: str = "", status: str = "", tier: str = "", source: str = "", p: int = 1):
        where, args = log_filter(q, status, tier, source)
        total = rt.db.one(f"SELECT COUNT(*) n FROM queries WHERE {where}", args)["n"]
        pages = max(1, -(-total // PAGE_SIZE))
        p = min(max(1, p), pages)
        rows = rt.db.rows(f"SELECT * FROM queries WHERE {where} ORDER BY id DESC LIMIT ? OFFSET ?",
                          [*args, PAGE_SIZE, (p - 1) * PAGE_SIZE])
        return page(request, "log.html", "log", rows=rows, total=total, p=p, pages=pages,
                    f={"q": q, "status": status, "tier": tier, "source": source}, tiers=TIERS)

    @app.get("/log.csv")
    def log_csv(q: str = "", status: str = "", tier: str = "", source: str = ""):
        where, args = log_filter(q, status, tier, source)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(LOG_COLUMNS)
        for r in rt.db.rows(f"SELECT {', '.join(LOG_COLUMNS)} FROM queries WHERE {where} ORDER BY id", args):
            # A leading quote stops spreadsheets from running text such as =CMD() as a formula.
            w.writerow(["'" + v if isinstance(v, str) and v[:1] in "=+-@\t\r" and v else v for v in r.values()])
        return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": "attachment; filename=cero_query_log.csv"})

    @app.get("/log/{query_id}", response_class=HTMLResponse)
    def detail(request: Request, query_id: int):
        row = rt.db.one("SELECT * FROM queries WHERE id = ?", (query_id,))
        if not row:
            raise HTTPException(404, "No such query")
        calls = rt.db.rows("SELECT * FROM model_calls WHERE query_id = ? ORDER BY id", (query_id,))
        return page(request, "detail.html", "log", row=row, trace=json.loads(row["trace"]), calls=calls)

    # ---------- results ----------
    @app.get("/compare", response_class=HTMLResponse)
    def compare(request: Request):
        return page(request, "compare.html", "compare", ev=cfg.read_json("results", "evaluation.json"),
                    retrieval=cfg.read_json("results", "retrieval_test.json") or cfg.read_json("results", "retrieval_dev.json"),
                    hyde=cfg.read_json("results", "hyde_test.json") or cfg.read_json("results", "hyde_dev.json"))

    @app.get("/sensitivity", response_class=HTMLResponse)
    def sensitivity(request: Request):
        return page(request, "sensitivity.html", "sensitivity", s=cfg.read_json("results", "sensitivity.json"))

    @app.get("/method", response_class=HTMLResponse)
    def method(request: Request):
        profile = LocalProfile(rt.db)
        return page(request, "method.html", "method", profile=list(profile.stages.values()), label=profile.label(),
                    labels=data.read_labels(cfg), splits={d: cfg.read_json("data", "splits", f"{d}.json") for d in DATASETS})

    @app.exception_handler(404)
    async def missing_page(request: Request, exc):
        if request.url.path.startswith("/api/"):
            return Response(json.dumps({"detail": getattr(exc, "detail", "Not found")}), 404, media_type="application/json")
        r = page(request, "missing.html", "")
        r.status_code = 404
        return r

    return app
