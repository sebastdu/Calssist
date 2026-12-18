"""Ajudas partilhadas: enviar um treino simulado completo, como o tracker faria."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import synth_session  # noqa: E402

from app.models import Training  # noqa: E402

from .test_uploads import Tracker  # noqa: E402


def upload_synth(client, db, tracker: Tracker, folder: Path, *, number: int, minutes: float = 40, seed: int = 1,
                 start: datetime | None = None) -> tuple[Training, dict]:
    truth = synth_session.generate(folder, number=number, minutes=minutes, seed=seed, device=tracker.id,
                                   start=start or datetime(2026, 12, 14, 18, 0, tzinfo=timezone.utc))
    gps, imu = (folder / "gps.csv").read_bytes(), (folder / "imu.csv").read_bytes()
    tracker.create(number, json.loads((folder / "meta.json").read_text()))
    tracker.upload(number, "gps.csv", gps)
    tracker.upload(number, "imu.csv", imu)
    assert tracker.complete(number, {"gps.csv": gps, "imu.csv": imu}).status_code == 200
    db.expire_all()
    return db.query(Training).filter_by(device_id=tracker.id, number=number).one(), truth
