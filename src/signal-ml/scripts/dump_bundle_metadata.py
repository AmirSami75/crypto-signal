#!/usr/bin/env python3
"""Dump a served model bundle's own metadata into JSON plus a human report.

The bundle lives inside the signal-ml container (joblib/pickle) and is loaded
there with joblib; this host-side script only uses the Python standard library
and writes the resulting files next to the bundle on the host.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_CONTAINER = "crypto-signal-signal-ml-1"
DEFAULT_BUNDLE = "/app/artifacts/models/_pooled_5m.joblib"
DEFAULT_OUTDIR = (
    Path(__file__).resolve().parents[1] / "artifacts" / "models"
)

# Executed inside the container via `docker exec -i <container> python -`.
CONTAINER_LOADER = r'''
import hashlib
import json
import os
import warnings

warnings.filterwarnings("ignore")
import joblib  # noqa: E402

path = os.environ["BUNDLE_PATH"]

h = hashlib.sha256()
with open(path, "rb") as fh:
    for chunk in iter(lambda: fh.read(1024 * 1024), b""):
        h.update(chunk)

bundle = joblib.load(path)
if isinstance(bundle, dict):
    metadata = bundle.get("metadata")
    feature_columns = bundle.get("feature_columns")
    model = bundle.get("model")
    points_model = bundle.get("points_model")
    top_level_keys = sorted(str(k) for k in bundle.keys())
else:
    metadata = getattr(bundle, "metadata", None)
    feature_columns = None
    model = bundle
    points_model = None
    top_level_keys = []

out = {
    "bundle_path": path,
    "file_bytes": os.path.getsize(path),
    "container_sha256": h.hexdigest(),
    "top_level_keys": top_level_keys,
    "metadata": metadata if metadata is not None else {},
    "metadata_is_dict": isinstance(metadata, dict),
    "feature_columns": feature_columns,
    "model_class": type(model).__name__ if model is not None else None,
    "points_model_class": type(points_model).__name__ if points_model is not None else None,
}
print(json.dumps(out, default=str))
'''


def run(cmd, *, input_text=None, check=True):
    proc = subprocess.run(
        cmd,
        input=input_text,
        text=True,
        capture_output=True,
        check=False,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            "command failed (%s): %s\nstderr:\n%s"
            % (proc.returncode, " ".join(cmd), proc.stderr.strip())
        )
    return proc


def container_mounts(container):
    proc = run(
        ["docker", "inspect", container, "--format", "{{json .Mounts}}"],
        check=False,
    )
    if proc.returncode != 0:
        return []
    try:
        return json.loads(proc.stdout or "[]")
    except json.JSONDecodeError:
        return []


def map_container_to_host(container_path, mounts):
    """Map a container path to its host bind source using the longest mount."""
    best = None
    norm = os.path.normpath(container_path)
    for m in mounts:
        dest = m.get("Destination")
        src = m.get("Source")
        if not dest or not src:
            continue
        dest_norm = os.path.normpath(dest)
        if norm == dest_norm or norm.startswith(dest_norm + os.sep):
            if best is None or len(dest_norm) > len(best[0]):
                best = (dest_norm, src)
    if best is None:
        return None
    dest_norm, src = best
    rel = os.path.relpath(norm, dest_norm)
    return os.path.normpath(os.path.join(src, rel))


def load_in_container(container, bundle_path):
    env = dict(os.environ)
    env["BUNDLE_PATH"] = bundle_path
    cmd = [
        "docker",
        "exec",
        "-i",
        "-e",
        "BUNDLE_PATH=%s" % bundle_path,
        container,
        "python",
        "-",
    ]
    proc = run(cmd, input_text=CONTAINER_LOADER)
    text = proc.stdout.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            "could not parse container output as JSON: %s\nstdout was:\n%s\nstderr:\n%s"
            % (exc, proc.stdout, proc.stderr)
        )


def sha256_of_file(path):
    h = hashlib.sha256()
    size = 0
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
            size += len(chunk)
    return h.hexdigest(), size


def missing(value, label="missing"):
    return value if value is not None else label


def build_report(wrapper, loader):
    md = wrapper["metadata"]
    pts = md.get("points") if isinstance(md.get("points"), dict) else {}
    pts_hold = pts.get("holdout") if isinstance(pts.get("holdout"), dict) else {}
    expect = (
        pts_hold.get("expectancy_at_threshold")
        if isinstance(pts_hold.get("expectancy_at_threshold"), dict)
        else {}
    )
    cal = md.get("calibration") if isinstance(md.get("calibration"), dict) else {}
    reach = cal.get("reach") if isinstance(cal.get("reach"), dict) else {}
    attainment = reach.get("attainment") if isinstance(reach.get("attainment"), dict) else {}
    feats = wrapper.get("feature_columns") or []

    lines = []
    lines.append("# Model bundle report: %s" % wrapper["bundle_basename"])
    lines.append("")
    lines.append("Generated at (UTC): %s" % wrapper["dumped_at_utc"])
    lines.append("")
    lines.append("## Bundle file")
    lines.append("")
    lines.append("- Container path: `%s`" % wrapper["bundle_file"])
    lines.append("- Host path: `%s`" % wrapper["host_bundle_path"])
    lines.append("- Size: %s bytes" % wrapper["file_bytes"])
    lines.append("- SHA-256: `%s`" % wrapper["sha256"])
    lines.append("- Top-level bundle keys: %s" % ", ".join(loader.get("top_level_keys") or []))
    lines.append("- Model class: %s" % missing(wrapper.get("model_class")))
    lines.append("- Points model class: %s" % missing(wrapper.get("points_model_class")))
    lines.append("- Metadata keys present: %s" % ", ".join(wrapper["metadata_keys"]))
    lines.append("")

    lines.append("## Identity")
    lines.append("")
    lines.append("- model_id: %s" % missing(md.get("model_id")))
    lines.append("- version: %s" % missing(md.get("version")))
    lines.append("- project_version: %s" % missing(md.get("project_version")))
    lines.append("- interval: %s" % missing(md.get("interval")))
    lines.append("- trained_at: %s" % missing(md.get("trained_at_utc")))
    symbols = md.get("symbols")
    lines.append(
        "- symbols: %s"
        % (", ".join(str(s) for s in symbols) if isinstance(symbols, list) else missing(symbols))
    )
    lines.append("- atr_window: %s" % missing(md.get("atr_window")))
    lines.append("- max_horizon: %s" % missing(md.get("max_horizon")))
    lines.append("- barrier_atr_bounds: %s" % missing(md.get("barrier_atr_bounds")))
    lines.append("")

    lines.append("## Features")
    lines.append("")
    lines.append("- Feature count: %s" % (len(feats) if feats else missing(None)))
    if feats:
        lines.append("- Feature list:")
        for i, name in enumerate(feats, 1):
            lines.append("  %d. `%s`" % (i, name))
    else:
        lines.append("- Feature list: missing (bundle has no `feature_columns`)")
    lines.append("")

    lines.append("## Labels")
    lines.append("")
    lines.append("- label_rows: %s" % missing(md.get("label_rows")))
    lines.append("- label_candles: %s" % missing(md.get("label_candles")))
    lines.append("")

    lines.append("## Splits")
    lines.append("")
    splits = md.get("splits")
    if splits is None:
        lines.append("- missing (`splits` key not present in metadata)")
    else:
        lines.append("- %s" % json.dumps(splits, sort_keys=True, default=str))
    lines.append("")

    lines.append("## Classification holdout and walk-forward metrics")
    lines.append("")
    hold = md.get("holdout") if isinstance(md.get("holdout"), dict) else {}
    wf = md.get("walk_forward") if isinstance(md.get("walk_forward"), dict) else {}
    for label, val in (
        ("holdout", hold),
        ("walk-forward", wf),
        ("walk_forward_metrics", md.get("walk_forward_metrics")),
        ("metrics", md.get("metrics")),
    ):
        if isinstance(val, dict) and val:
            lines.append("- %s: %s" % (label, json.dumps(val, sort_keys=True, default=str)))
    lines.append("- log loss: %s" % missing(md.get("log_loss", hold.get("log_loss"))))
    lines.append(
        "- balanced accuracy: %s"
        % missing(md.get("balanced_accuracy", hold.get("balanced_accuracy")))
    )
    lines.append("- macro F1: %s" % missing(md.get("macro_f1", hold.get("macro_f1"))))
    if not any(
        k in md
        for k in (
            "holdout",
            "walk_forward",
            "walk_forward_metrics",
            "metrics",
            "log_loss",
            "balanced_accuracy",
            "macro_f1",
        )
    ):
        lines.append("- Not present in the bundle metadata (only the keys listed above were found).")
    lines.append("")

    lines.append("## Points head")
    lines.append("")
    lines.append("- enabled: %s" % missing(pts.get("enabled")))
    lines.append("- objective: %s" % missing(pts.get("objective")))
    lines.append("- mistake_weight: %s" % missing(pts.get("mistake_weight")))
    lines.append("- threshold: %s" % missing(pts.get("threshold")))
    for key, label in (
        ("rows", "holdout rows"),
        ("mae", "holdout MAE"),
        ("rmse", "holdout RMSE"),
        ("mean_predicted_r", "mean predicted R"),
        ("mean_realized_r", "mean realised R"),
        ("spearman", "holdout spearman"),
        ("selected_share", "selected share"),
        ("top_decile_r", "top-decile R"),
    ):
        lines.append("- %s: %s" % (label, missing(pts_hold.get(key))))
    lines.append("- expectancy at threshold:")
    for key, label in (
        ("trades", "trades"),
        ("mean_r", "mean R"),
        ("stderr", "stderr"),
        ("lower_bound_95", "lower bound 95%"),
        ("win_rate", "win rate"),
    ):
        lines.append("  - %s: %s" % (label, missing(expect.get(key))))
    lines.append("")

    lines.append("## Calibration")
    lines.append("")
    lines.append("- method: %s" % missing(cal.get("method")))
    lines.append("- selected: %s" % missing(cal.get("selected")))
    lines.append("- attempted: %s" % missing(cal.get("attempted")))
    lines.append("- improved: %s" % missing(cal.get("improved")))
    lines.append("- reach ceiling: %s" % missing(reach.get("ceiling")))
    lines.append("- reach ceiling_quantile: %s" % missing(reach.get("ceiling_quantile")))
    lines.append("- reach maximum: %s" % missing(reach.get("maximum")))
    if attainment:
        lines.append("- attainment:")
        for key in sorted(attainment, key=lambda x: str(x)):
            lines.append("  - %s: %s" % (key, attainment[key]))
    else:
        lines.append("- attainment: missing")
    lines.append("")

    lines.append("## Thresholds and reach")
    lines.append("")
    lines.append("- points threshold: %s" % missing(pts.get("threshold")))
    lines.append(
        "- calibration selected/attempted: %s / %s"
        % (missing(cal.get("selected")), missing(cal.get("attempted")))
    )
    if reach:
        lines.append("- reach: %s" % json.dumps(reach, sort_keys=True, default=str))
    else:
        lines.append("- reach: missing")
    lines.append("")

    lines.append("## Missing fields")
    lines.append("")
    absent = []
    for name, key in (
        ("model_id", "model_id"),
        ("version", "version"),
        ("splits", "splits"),
    ):
        if key not in md:
            absent.append(name)
    if not any(
        k in md
        for k in ("holdout", "log_loss", "balanced_accuracy", "macro_f1")
    ):
        absent.append("classification holdout metrics (log loss, balanced accuracy, macro F1)")
    if not any(k in md for k in ("walk_forward", "walk_forward_metrics")):
        absent.append("walk-forward metrics")
    if absent:
        for name in absent:
            lines.append("- %s: not present" % name)
    else:
        lines.append("- none of the checked fields are missing")
    lines.append("")

    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Dump served model bundle metadata to JSON and a markdown report."
    )
    parser.add_argument(
        "--bundle",
        default=DEFAULT_BUNDLE,
        help="Container path to the joblib bundle (default: %s)" % DEFAULT_BUNDLE,
    )
    parser.add_argument(
        "--outdir",
        default=None,
        help="Host output directory (default: host dir mapped to the bundle's container dir)",
    )
    parser.add_argument(
        "--container",
        default=DEFAULT_CONTAINER,
        help="Container name (default: %s)" % DEFAULT_CONTAINER,
    )
    args = parser.parse_args(argv)

    mounts = container_mounts(args.container)
    mapped_host = map_container_to_host(args.bundle, mounts)
    if args.outdir:
        outdir = Path(args.outdir)
    elif mapped_host:
        outdir = Path(mapped_host).parent
    else:
        outdir = DEFAULT_OUTDIR
    outdir.mkdir(parents=True, exist_ok=True)

    loader = load_in_container(args.container, args.bundle)

    host_bundle = mapped_host or str(outdir / os.path.basename(args.bundle))
    if not os.path.exists(host_bundle):
        raise RuntimeError(
            "host bundle path not found: %s (container path %s)" % (host_bundle, args.bundle)
        )
    host_sha, host_size = sha256_of_file(host_bundle)
    if loader.get("container_sha256") and loader["container_sha256"] != host_sha:
        raise RuntimeError(
            "sha256 mismatch between container (%s) and host (%s)"
            % (loader["container_sha256"], host_sha)
        )
    if loader.get("file_bytes") is not None and int(loader["file_bytes"]) != host_size:
        raise RuntimeError(
            "size mismatch between container (%s) and host (%s)"
            % (loader["file_bytes"], host_size)
        )

    metadata = loader.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
    feature_columns = loader.get("feature_columns")
    if not isinstance(feature_columns, list):
        feature_columns = []

    basename = os.path.basename(args.bundle)
    stem = basename[:-7] if basename.endswith(".joblib") else basename
    dumped_at = datetime.now(timezone.utc).isoformat()

    wrapper = {
        "bundle_file": args.bundle,
        "bundle_basename": basename,
        "host_bundle_path": host_bundle,
        "file_bytes": host_size,
        "sha256": host_sha,
        "dumped_at_utc": dumped_at,
        "metadata_keys": sorted(str(k) for k in metadata.keys()),
        "feature_columns": feature_columns,
        "feature_count": len(feature_columns),
        "top_level_keys": loader.get("top_level_keys", []),
        "model_class": loader.get("model_class"),
        "points_model_class": loader.get("points_model_class"),
        "metadata": metadata,
    }

    json_path = outdir / (stem + ".metadata.json")
    report_path = outdir / (stem + ".REPORT.md")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(wrapper, fh, indent=2, sort_keys=False, default=str)
        fh.write("\n")
    report = build_report(wrapper, loader)
    with open(report_path, "w", encoding="utf-8") as fh:
        fh.write(report)

    print("wrote %s" % json_path)
    print("wrote %s" % report_path)
    print("metadata keys: %s" % ", ".join(wrapper["metadata_keys"]))
    print("sha256: %s" % host_sha)
    return 0


if __name__ == "__main__":
    sys.exit(main())
