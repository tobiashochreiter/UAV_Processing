"""
SfM module: talks to NodeODM via PyODM.
Infrastructure (Docker, RAM, start/stop) lives in odm_service.py.
Channel/mode definitions live in config/sensors.py.
"""
import sys, os
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from pyodm import Node
from pyodm.exceptions import NodeConnectionError, NodeResponseError
import json
import time
import core.sfm.odm_service as odm_service
from config.handler import get_config_odm, ODM_PRESETS
from utils.file_handler import collect_images, count_images_per_channel
from utils.raster import build_overviews
from config.sensors import resolve_channels, get_channels



RESULT_FILES = {
    "orthophoto": "odm_orthophoto/odm_orthophoto.tif",
    "dsm": "odm_dem/dsm.tif",
    "dtm": "odm_dem/dtm.tif",
    "point_cloud": "odm_georeferencing/odm_georeferenced_model.laz",
    "report": "odm_report/report.pdf",
    "stats": "odm_report/stats.json",
}


CALIBRATION_MODES = {
    "none":  {"odm_option": "none",         "use_cal_dirs": False},
    "panel": {"odm_option": "none",         "use_cal_dirs": True},
    "odm":   {"odm_option": "camera+sun",   "use_cal_dirs": False},
}

def get_node() -> Node:
    """Build a PyODM Node from the odm config (works for local and remote)."""
    cfg = get_config_odm()
    return Node(cfg["host"], int(cfg["port"]), timeout=int(cfg["timeout"]))


def check_node() -> dict:
    """Ping the node and return basic info, or raise a readable error.

    Returns e.g. {"version": "2.x", "engine": "...", "task_queue_count": 0, "max_images": None}
    """
    node = get_node()
    try:
        info = node.info()
    except NodeConnectionError as e:
        cfg = get_config_odm()
        raise ConnectionError(
            f"NodeODM not reachable at {cfg['host']}:{cfg['port']}: {e}"
        ) from e

    return {
        "version": info.version,
        "engine": info.engine,
        "task_queue_count": info.task_queue_count,
        "max_images": info.max_images,   # None = no limit
    }

def build_options(preset: str | None = None, overrides: dict | None = None) -> dict:
    """Merge order: defaults/YAML -> preset -> explicit overrides (last wins)."""
    options = dict(get_config_odm()["options"])
    if preset:
        if preset not in ODM_PRESETS:
            raise ValueError(f"Unknown preset '{preset}'. Use one of {list(ODM_PRESETS)}.")
        options.update(ODM_PRESETS[preset])
    options.update(overrides or {})
    return options


def band_names_for(channels: set[str]) -> list[str]:
    """Translate file suffixes (e.g. 'RE') to band names (e.g. 'RedEdge')."""
    mapping = get_channels()
    return sorted(mapping[c] for c in channels)


def apply_primary_band(options: dict, channels: set[str]) -> dict:
    """Make sure the primary band (alignment reference) is part of the image set.

    Only relevant if more than one channel is processed. If the user set no
    primary band, the first available band is used (Green preferred for M3M).
    """
    options = dict(options)
    if len(channels) < 2:
        options.pop("primary-band", None)   # single band: nothing to align
        return options

    bands = band_names_for(channels)
    primary = options.get("primary-band")
    if primary is None or primary == "auto":
        options["primary-band"] = "Green" if "Green" in bands else bands[0]
    elif primary not in bands:
        raise ValueError(
            f"Primary band '{primary}' is not in the selected channels {bands}."
        )
    return options


def resolve_calibration(calibration: str, dirs: list[str]) -> tuple[list[str], dict]:
    """Return (image dirs, ODM option overrides) for a calibration mode."""
    if calibration not in CALIBRATION_MODES:
        raise ValueError(f"Unknown calibration '{calibration}'. Use one of {list(CALIBRATION_MODES)}.")
    cfg = CALIBRATION_MODES[calibration]

    if cfg["use_cal_dirs"]:
        # Use the "_cal" copies written by the radiometry step
        dirs = [f"{d}_cal" if d else d for d in dirs]
        missing = [d for d in dirs if d and not Path(d).is_dir()]
        if missing:
            raise FileNotFoundError(f"Calibrated folders missing, run radiometry first: {missing}")

    return dirs, {"radiometric-calibration": cfg["odm_option"]}


def start_task(
    mode: str,
    dirs: list[str],
    run_dir: str,
    calibration: str = "none",
    preset: str | None = None,
    overrides: dict | None = None,
    custom_channels: set[str] | None = None,
    name: str = "uav",
    gcp_file: str | None = None
) -> str:
    """Collect images, create the ODM task and write run_info.json.

    create_task uploads all images and then starts processing on the node;
    it returns after the upload, so this call does not wait for completion.
    Returns the task uuid.
    """
    # Resolve calibration first: it decides which folders are used
    dirs, calib_overrides = resolve_calibration(calibration, dirs)

    channels = resolve_channels(mode, custom_channels)
    images = collect_images(dirs, channels)
    if not images:
        raise ValueError(f"No images found for channels {sorted(channels)}.")

    # NodeODM stores files by name only: duplicates would silently overwrite each other
    names = [Path(p).name for p in images]
    if len(names) != len(set(names)):
        seen: set[str] = set()
        dupes = sorted({n for n in names if n in seen or seen.add(n)})
        raise ValueError(f"{len(dupes)} duplicate file names across folders, e.g. {dupes[0]}")
    
    if gcp_file:
    # NodeODM picks up the GCP file by its name
        if Path(gcp_file).name != "gcp_list.txt":
            raise ValueError("GCP file must be named gcp_list.txt")
        images.append(gcp_file)

    # Explicit overrides win over the calibration settings
    options = apply_primary_band(
        build_options(preset, {**calib_overrides, **(overrides or {})}), channels
    )

    # Check the node BEFORE the (long) upload; raises a readable error if unreachable
    node_info = check_node()

    node = get_node()
    started = time.time()
    task = node.create_task(images, options, name=name)

    # Store everything needed to reproduce and compare runs later
    run_path = Path(run_dir) / task.uuid
    run_path.mkdir(parents=True, exist_ok=True)
    run_info = {
        "uuid": task.uuid,
        "name": name,
        "mode": mode,
        "calibration": calibration,
        "channels": sorted(channels),
        "bands": band_names_for(channels),
        "n_images": len(images),
        "preset": preset,
        "options": options,
        "node": node_info,
        "started_unix": started,
        "source_dirs": dirs,
        "gcp_file": gcp_file,
        "resources": {"docker_ram_gb": odm_service.docker_available_ram_gb(),
                      "docker_cpus": odm_service.docker_available_cpus()},
    }
    with open(run_path / "run_info.json", "w", encoding="utf-8") as f:
        json.dump(run_info, f, indent=2)

    return task.uuid


def get_task_status(uuid: str) -> dict:
    """Return a compact status dict for the GUI.

    status: QUEUED | RUNNING | FAILED | COMPLETED | CANCELED
    progress: 0-100 (as reported by the node)
    processing_s: processing time measured by the node (excludes upload), None if not started
    """
    node = get_node()
    try:
        info = node.get_task(uuid).info()
    except NodeConnectionError as e:
        raise ConnectionError(f"NodeODM not reachable: {e}") from e
    except NodeResponseError as e:
        # Typically: task unknown (removed by node cleanup or node restarted without volume)
        raise LookupError(f"Task {uuid} not found on node: {e}") from e

    # The node reports -1 while the task has not started processing yet
    processing_s = info.processing_time / 1000 if info.processing_time >= 0 else None

    return {
        "uuid": uuid,
        "status": info.status.name,
        "progress": float(info.progress),
        "processing_s": processing_s,
        "images_count": info.images_count,
        "last_error": info.last_error or None,
    }


def get_task_log(uuid: str, tail: int = 50) -> list[str]:
    """Return the last `tail` lines of the ODM console output (useful on failure)."""
    node = get_node()
    lines = node.get_task(uuid).output()
    return lines[-tail:]


def is_finished(status: str) -> bool:
    """True if the task will not change its status anymore."""
    return status in {"COMPLETED", "FAILED", "CANCELED"}


def cancel_task(uuid: str) -> bool:
    """Cancel a running task (the node keeps it, results so far stay available)."""
    return get_node().get_task(uuid).cancel()


def update_run_info(run_dir: str, uuid: str, **fields) -> dict:
    """Merge new fields into run_info.json of a task and return the result."""
    path = Path(run_dir) / uuid / "run_info.json"
    with open(path, "r", encoding="utf-8") as f:
        run_info = json.load(f)
    run_info.update(fields)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(run_info, f, indent=2)
    return run_info


def finalize_run(run_dir: str, uuid: str) -> dict:
    """Write the final status, processing time and (on failure) the log tail to run_info.json.

    Call this once get_task_status() reports a finished task.
    """
    status = get_task_status(uuid)
    fields = {
        "final_status": status["status"],
        "processing_s": status["processing_s"],
        "finished_unix": time.time(),
    }
    if status["status"] == "FAILED":
        fields["error"] = status["last_error"]
        fields["log_tail"] = get_task_log(uuid)
    return update_run_info(run_dir, uuid, **fields)



def download_results(uuid: str, run_dir: str, progress_callback=None) -> dict:
    """Download all assets of a finished task into <run_dir>/<uuid>/results.

    progress_callback(percent: float) is called by PyODM during the download
    (can be wired to st.progress). Returns {key: absolute path} for the
    result files that actually exist.
    """
    status = get_task_status(uuid)
    if status["status"] != "COMPLETED":
        raise RuntimeError(f"Task is {status['status']}, results are only available when COMPLETED.")

    results_dir = Path(run_dir) / uuid / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    task = get_node().get_task(uuid)
    # Downloads all.zip and extracts it into the destination folder
    task.download_assets(str(results_dir), progress_callback=progress_callback)

    found = find_results(results_dir)
    
    for key in ("orthophoto", "dsm"):
        if key in found:
            try:
                build_overviews(found[key])
            except Exception as ex:
                # Not critical: previews are just slower without overviews
                print(f"[SfM] Could not build overviews for {key}: {ex}")

    update_run_info(run_dir, uuid, results_dir=str(results_dir), results=found)
    return found


def find_results(results_dir: str | Path) -> dict[str, str]:
    """Return {key: path} for all expected result files that exist in results_dir."""
    results_dir = Path(results_dir)
    return {
        key: str(results_dir / rel)
        for key, rel in RESULT_FILES.items()
        if (results_dir / rel).is_file()
    }


def remove_task(uuid: str) -> bool:
    """Delete the task on the node (frees disk space there). Local results stay."""
    return get_node().get_task(uuid).remove()


def list_runs(run_dir: str) -> list[dict]:
    """Return all run_info.json contents found in run_dir, newest first."""
    runs = []
    for f in Path(run_dir).glob("*/run_info.json"):
        try:
            with open(f, "r", encoding="utf-8") as fh:
                runs.append(json.load(fh))
        except Exception:
            # Skip unreadable or half-written files instead of crashing the GUI
            continue
    return sorted(runs, key=lambda r: r.get("started_unix", 0), reverse=True)


if __name__ == "__main__":
    
    # Manual test: start NodeODM first, then run this file
     
    print(check_node())

    input_dir = r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\test_subset_ms"
    odm_dir = r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\odm_runs"

    uuid = start_task(
        mode="ms_all",
        dirs=[r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\test_subset_ms"],
        run_dir=odm_dir,
        preset="test",
        calibration='none',
        name="pipeline_test_ms",
    )
    print(uuid)

    while True:
        s = get_task_status(uuid)
        print(f"{s['status']:<10} {s['progress']:5.1f} %  {s['processing_s']}")
        if is_finished(s["status"]):
            break
        time.sleep(5)
    print(finalize_run(odm_dir, uuid))


    res = download_results(uuid, odm_dir, progress_callback=lambda p: print(f"{p:.0f} %"))
    print(res)