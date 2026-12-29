"""Records evaluation runs in a local MLflow database (data/mlflow.db). View with:
   mlflow ui --backend-store-uri sqlite:///data/mlflow.db
"""
from __future__ import annotations

import logging
import re


def log_run(cfg, name: str, params: dict, metrics: dict, files: list[str]) -> None:
    import mlflow
    logging.getLogger("alembic").setLevel(logging.ERROR)
    logging.getLogger("mlflow").setLevel(logging.ERROR)
    mlflow.set_tracking_uri(f"sqlite:///{(cfg.root / 'data/mlflow.db').as_posix()}")
    if mlflow.get_experiment_by_name("cero") is None:
        mlflow.create_experiment("cero", artifact_location=(cfg.root / "mlartifacts").as_uri())
    mlflow.set_experiment("cero")
    with mlflow.start_run(run_name=name):
        mlflow.log_params(params)
        mlflow.log_metrics({re.sub(r"[^\w\-./ ]", "_", k): v for k, v in metrics.items() if v is not None})
        for f in files:
            if (cfg.root / f).exists():
                mlflow.log_artifact(str(cfg.root / f))
