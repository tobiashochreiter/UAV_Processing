import sys
from pathlib import Path
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ui.components import open_folder_dialog, open_file_dialog
from config.handler import load_config, get_config_odm, update_config_odm, ODM_PRESETS
from config.sensors import get_modes, get_channels
import core.sfm.odm_service as odm_service
from core.sfm import main as sfm



def render_sfm_tab():
    st.header("4. Structure from Motion (SfM) & Orthomosaic")
    st.write("Put together images to 3D models and orthomosaics with OpenDroneMap (ODM).")

    cfg = get_config_odm()

    # ---------- 1. Node connection and status ----------
    with st.expander("⚙️ Node settings"):
        c1, c2, c3 = st.columns(3)
        node_mode = c1.selectbox("Node mode", ["local", "remote"],
                                 index=["local", "remote"].index(cfg["mode"]))
        host = c2.text_input("Host", value=cfg["host"])
        port = c3.number_input("Port", value=int(cfg["port"]), step=1)
        if st.button("Save node settings"):
            update_config_odm({"mode": node_mode, "host": host, "port": int(port)})
            st.rerun()

    status = odm_service.get_status(cfg["mode"], cfg["host"], int(cfg["port"]))
    messages = {
        "READY": ("success", "NodeODM is ready."),
        "NO_DOCKER": ("error", "Docker not found. Install Docker Desktop first."),
        "DOCKER_OFF": ("warning", "Docker is installed but not running. Please start Docker Desktop."),
        "NODE_OFF": ("info", "NodeODM is not running."),
        "REMOTE_OFF": ("error", f"Remote node {cfg['host']}:{cfg['port']} not reachable."),
    }
    level, text = messages[status]
    getattr(st, level)(text)

    if cfg["mode"] == "local":
        b1, b2 = st.columns(2)
        if status == "NODE_OFF" and b1.button("Start NodeODM"):
            with st.spinner("Starting container (first start downloads the image, ~1 GB)..."):
                try:
                    odm_service.start_from_config()
                    st.rerun()
                except Exception as ex:
                    st.error(f"Could not start NodeODM: {ex}")
        if status == "READY" and b2.button("Stop NodeODM"):
            try:
                odm_service.stop_from_config()
                st.rerun()
            except Exception as ex:
                st.error(f"Could not stop NodeODM: {ex}")

    st.markdown("---")

    # ---------- 2. Select data source ----------
    full_cfg = load_config()
    missions = full_cfg.get("paths", {}).get("missions", {})
    out_dir = full_cfg.get("paths", {}).get("out_dir", "")
    if not out_dir:
        st.warning("No out_dir in config, execute file sorter first!")
        return
    run_dir = str(Path(out_dir) / "odm_runs")

    source = st.radio("Data source", ["Mission / flight", "Custom folders"],
                      horizontal=True, key="sfm_source")

    if source == "Mission / flight":
        if not missions:
            st.warning("No missions found, execute file sorter first!")
            return
        c1, c2 = st.columns(2)
        mission = c1.selectbox("Mission", list(missions.keys()), key="mission_sfm")
        flights = missions[mission].get("flights", {})
        flight = c2.selectbox("Flight", list(flights.keys()), key="flight_sfm")
        if not flight:
            st.error(f"No flights for mission '{mission}' found.")
            return
        rgb_dir = flights[flight].get("rgb_dir", "")
        ms_dir = flights[flight].get("ms_dir", "")
        run_label = mission
    else:
        for key in ("sfm_rgb_dir", "sfm_ms_dir"):
            st.session_state.setdefault(key, "")
        c1, c2 = st.columns(2)
        with c1:
            if st.button("📁 Browse RGB folder", key="btn_sfm_rgb"):
                p = open_folder_dialog()
                if p:
                    st.session_state["sfm_rgb_dir"] = p
                    st.rerun()
            rgb_dir = st.text_input("RGB folder (optional)", key="sfm_rgb_dir")
        with c2:
            if st.button("📁 Browse MS folder", key="btn_sfm_ms"):
                p = open_folder_dialog()
                if p:
                    st.session_state["sfm_ms_dir"] = p
                    st.rerun()
            ms_dir = st.text_input("MS folder (optional)", key="sfm_ms_dir")
        run_label = Path(rgb_dir or ms_dir).name or "custom"

    # ---------- 3. Processing options ----------
    modes = get_modes()
    channel_names = get_channels()

    c1, c2, c3 = st.columns(3)
    mode = c1.selectbox("Channels", list(modes.keys()) + ["custom"], key="sfm_mode")
    calibration = c2.selectbox("Calibration", list(sfm.CALIBRATION_MODES.keys()), key="sfm_calib")
    preset = c3.selectbox("Preset", list(ODM_PRESETS.keys()), key="sfm_preset")

    custom_channels = None
    if mode == "custom":
        custom_channels = set(st.multiselect(
            "Select channels", list(channel_names.keys()),
            format_func=lambda c: f"{c} ({channel_names[c]})", key="sfm_custom"))

    if mode == "rgb" and calibration == "odm":
        st.warning("ODM's internal calibration is designed for multispectral data, not RGB JPGs.")

    # ---------- 4. Image count and RAM check ----------
    images = []
    try:
        dirs, _ = sfm.resolve_calibration(calibration, [rgb_dir, ms_dir])
        channels = sfm.resolve_channels(mode, custom_channels)
        images = sfm.collect_images(dirs, channels)
    except Exception as ex:
        st.error(str(ex))

    needed = odm_service.estimate_needed_ram_gb(len(images))
    available = odm_service.docker_available_ram_gb() if cfg["mode"] == "local" else None
    st.caption(f"{len(images)} images selected, estimated RAM need ~{needed:.1f} GB"
               + (f", Docker has {available:.1f} GB" if available else ""))
    if available and needed > available * 0.85:
        st.warning("Rough estimate: RAM might be tight for this set (the estimate is conservative). "
                   "If the task fails with exit code 137, lower the quality or give Docker more memory.")
        st.code(odm_service.wslconfig_hint(), language="ini")

    # ---------- 5. Start task ----------
    if st.button("Start ODM task", type="primary", disabled=(status != "READY" or not images)):
        with st.spinner(f"Uploading {len(images)} images..."):
            try:
                new_uuid = sfm.start_task(
                    mode=mode, dirs=[rgb_dir, ms_dir], run_dir=run_dir,
                    calibration=calibration, preset=preset,
                    custom_channels=custom_channels,
                    name=f"{run_label}_{mode}_{calibration}",
                )
                st.session_state["odm_uuid"] = new_uuid
                st.session_state["sfm_run"] = new_uuid   # select the new run once
            except Exception as ex:
                st.error(f"Could not start task: {ex}")

    st.markdown("---")

    # ---------- 6. Monitor a task (new or earlier run) ----------
    runs = sfm.list_runs(run_dir) if Path(run_dir).is_dir() else []
    run_ids = [r["uuid"] for r in runs]
    new_uuid = st.session_state.get("odm_uuid")
    if new_uuid and new_uuid not in run_ids:
        run_ids.insert(0, new_uuid)

    if run_ids:
        labels = {r["uuid"]: f"{r['name']} ({r['uuid'][:8]})" for r in runs}
        # Drop a stale selection that is no longer in the list
        if st.session_state.get("sfm_run") not in run_ids:
            st.session_state["sfm_run"] = run_ids[0]
        uuid = st.selectbox("Run", run_ids, key="sfm_run",
                            format_func=lambda u: labels.get(u, u))
        _task_monitor(uuid, run_dir)
    else:
        st.info("No ODM runs yet.")


@st.fragment(run_every=5)
def _task_monitor(uuid: str, run_dir: str):
    """Poll the node every 5 s; only this fragment reruns, not the whole page."""
    try:
        s = sfm.get_task_status(uuid)
    except LookupError as ex:
        st.warning(str(ex))
        return
    except ConnectionError as ex:
        st.error(str(ex))
        return

    st.progress(min(s["progress"], 100.0) / 100, text=f"{s['status']} ({s['progress']:.0f} %)")
    if s["processing_s"] is not None:
        st.caption(f"Processing time on node: {s['processing_s'] / 60:.1f} min")

    if s["status"] in ("RUNNING", "QUEUED"):
        if st.button("Cancel task", key=f"cancel_{uuid}"):
            sfm.cancel_task(uuid)

    if s["status"] == "FAILED":
        st.error(s["last_error"] or "Task failed.")
        with st.expander("ODM log (last lines)"):
            st.code("\n".join(sfm.get_task_log(uuid)), language="text")

    if s["status"] == "COMPLETED":
        if st.button("Download results", key=f"dl_{uuid}"):
            bar = st.progress(0.0, text="Downloading...")
            try:
                found = sfm.download_results(
                    uuid, run_dir,
                    progress_callback=lambda p: bar.progress(min(p, 100) / 100, text="Downloading..."))
                sfm.finalize_run(run_dir, uuid)
                st.success("Results downloaded.")
                st.json(found)
            except Exception as ex:
                st.error(f"Download failed: {ex}")
