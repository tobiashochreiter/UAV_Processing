import sys
from pathlib import Path
import streamlit as st
import rasterio

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from config.handler import load_config
import core.sfm.odm_service as odm_service
from core.sfm import main as sfm
from core.results.main import get_index, visualize_index, index_preview,plot_index, STYLE
from utils.raster import preview_rgb



@st.cache_data(show_spinner=False)
def _cached_rgb_preview(path: str, mtime: float, max_size: int):
    return preview_rgb(path, max_size=max_size)


@st.cache_data(show_spinner=False)
def _cached_index_preview(ortho: str, name: str, mtime: float, max_size: int):
    return index_preview(ortho, name, max_size)

def render_results_tab():
    st.header("5. Results")
    st.write("Display of Results and calulate indices.")

    out_dir = load_config().get("paths", {}).get("out_dir", "")
    run_dir = Path(out_dir) / "odm_runs"
    runs = [r for r in sfm.list_runs(str(run_dir)) if r.get("results")] if run_dir.is_dir() else []
    if not runs:
        st.info("No downloaded ODM results yet.")
        return

    labels = {r["uuid"]: f"{r['name']} ({r['uuid'][:8]})" for r in runs}
    uuid = st.selectbox("Run", list(labels), format_func=labels.get, key="res_run")
    run = next(r for r in runs if r["uuid"] == uuid)
    ortho = run["results"].get("orthophoto")
    if not ortho:
        st.warning("This run has no orthophoto.")
        return
    results_dir = run["results_dir"]
    mtime = Path(ortho).stat().st_mtime
    
    st.caption(f"{run['mode']} | {run['calibration']} | {run['n_images']} images")
    max_size = st.select_slider("Preview size (px)", [750, 1500, 3000], value=1500)
    if ortho:
        st.image(_cached_rgb_preview(ortho, mtime, max_size), caption="Orthophoto (false colour if multispectral)")

    # indices are only offered if the needed bands exist in this ortho

    with rasterio.open(ortho) as src:
        bands = set(src.descriptions)
    from core.results.indices import INDICES
    available = [n for n, (_, need) in INDICES.items() if need <= bands]
    if not available:
        st.info("No spectral index possible with this run (needs multispectral bands).")
        return
    if run.get("calibration") != "panel":
        st.warning("Run is not panel-calibrated: values are not reflectance, indices are only indicative.")

    name = st.selectbox("Index", available, key="res_index")
    data, extent = _cached_index_preview(ortho, name, mtime, max_size)
    st.pyplot(plot_index(data, extent, name))
    if st.button("Compute full-resolution index (GeoTIFF)"):
        with st.spinner(f"Computing {name} in full resolution..."):
            tif = get_index(ortho, results_dir, name)
        st.success(f"Saved: {tif}")



