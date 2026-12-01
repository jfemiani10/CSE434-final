"""Measure layout defects for an existing run (no LLM calls).

    python experiments/measure_layout.py <run_id>

Re-runs each scene's final rendered code through the layout probe in Manim's
--dry_run mode (no video written, so it's fast) and writes
results/tables/<run_id>_layout.csv. Used to backfill runs made before the
checker existed, and to validate the checker against human clarity ratings
(it prints that comparison when the run has ratings).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from c2a.config import LOGS_DIR, RENDER_TIMEOUT_S, ROOT, TABLES_DIR
from c2a.logging_utils import read_logs

RATINGS_DIR = ROOT / "results" / "ratings"


def final_successes(rows: list[dict]) -> list[dict]:
    """Last successful attempt per (condition, concept, scene)."""
    last: dict[tuple, dict] = {}
    for r in sorted(rows, key=lambda r: r["attempt"]):
        if r["success"]:
            last[(r["condition"], r["concept_id"], r["scene_idx"])] = r
    return list(last.values())


def probe(code_path: Path, scene: str) -> list[dict] | None:
    with tempfile.TemporaryDirectory() as tmp:
        side = Path(tmp) / "layout.json"
        cmd = [sys.executable, "-m", "c2a.layout_probe", str(side), "--",
               "-ql", "--dry_run", "--media_dir", tmp, str(code_path), scene]
        try:
            subprocess.run(cmd, capture_output=True, text=True, timeout=RENDER_TIMEOUT_S,
                           stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return None
        return json.loads(side.read_text())["defects"] if side.exists() else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_id")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    finals = final_successes(read_logs([LOGS_DIR / args.run_id]))
    by_code: dict[str, dict] = {}
    for r in finals:
        by_code.setdefault(hashlib.sha256((ROOT / r["code_path"]).read_bytes()).hexdigest(), r)

    def job(item):
        digest, r = item
        return digest, probe(ROOT / r["code_path"], f"Scene{r['scene_idx']}")

    with ThreadPoolExecutor(args.workers) as pool:  # each probe is its own subprocess
        results = dict(pool.map(job, by_code.items()))

    rows = []
    for r in finals:
        defects = results[hashlib.sha256((ROOT / r["code_path"]).read_bytes()).hexdigest()]
        rows.append({
            "condition": r["condition"], "concept_id": r["concept_id"], "tier": r["tier"],
            "scene_idx": r["scene_idx"], "attempt": r["attempt"], "code_path": r["code_path"],
            "measured": defects is not None,
            "n_defects": len(defects or []),
            "n_overlap": sum(d["type"] == "overlap" for d in defects or []),
            "n_off_frame": sum(d["type"] == "off_frame" for d in defects or []),
            "defects": json.dumps(defects or []),
        })
    df = pd.DataFrame(rows)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    out = TABLES_DIR / f"{args.run_id}_layout.csv"
    df.to_csv(out, index=False)

    df["has_defect"] = df["n_defects"] > 0
    print(df.groupby("condition")[["has_defect", "n_overlap", "n_off_frame"]].agg(
        {"has_defect": "mean", "n_overlap": "sum", "n_off_frame": "sum"}).rename(
        columns={"has_defect": "layout_defect_rate"}).round(3))
    print(f"\n{(~df['measured']).sum()} scene(s) could not be measured")
    print(f"Wrote {out.relative_to(ROOT)}")

    key = RATINGS_DIR / f"{args.run_id}_key.csv"
    if key.exists():
        ratings = [pd.read_csv(f) for f in RATINGS_DIR.glob(f"{args.run_id}_*.csv") if f != key]
        if ratings:
            k = pd.read_csv(key)
            clar = pd.concat(ratings).groupby("video_id")["clarity"].mean()
            m = df.merge(k, on=["condition", "concept_id", "scene_idx", "attempt"]).drop_duplicates("video_id")
            m["clarity"] = m["video_id"].map(clar)
            print("\n== Checker vs. human clarity (distinct rated videos) ==")
            print(m.groupby("has_defect")["clarity"].agg(["count", "mean"]).round(2))
            print(m.sort_values("clarity")[["video_id", "concept_id", "scene_idx", "clarity", "n_overlap", "n_off_frame"]]
                  .to_string(index=False))


if __name__ == "__main__":
    main()
