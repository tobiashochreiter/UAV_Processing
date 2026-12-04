"""
Infrastructure for NodeODM: Docker checks, RAM detection, start/stop.
For mode == "remote" only nodeodm_reachable() is relevant.
"""
import os
import shutil
import subprocess
from pathlib import Path
import time
import psutil
import requests

from config.handler import get_config_odm, load_config

COMPOSE_FILE = Path(__file__).resolve().parents[2] / "config" / "docker-compose.yaml"


# ---------- Passive checks (fast, no side effects) ----------

def docker_installed() -> bool:
    return shutil.which("docker") is not None


def docker_running() -> bool:
    try:
        r = subprocess.run(["docker", "info"], capture_output=True, timeout=10)
        return r.returncode == 0
    except Exception:
        return False


def nodeodm_reachable(host: str = "localhost", port: int = 3000) -> bool:
    try:
        return requests.get(f"http://{host}:{port}/info", timeout=3).ok
    except Exception:
        return False


# ---------- Resources ----------

def docker_available_ram_gb() -> float | None:
    """RAM the Docker VM actually has (independent of .wslconfig)."""
    try:
        r = subprocess.run(
            ["docker", "info", "--format", "{{.MemTotal}}"],
            capture_output=True, text=True, timeout=10, check=True,
        )
        return int(r.stdout.strip()) / 1024**3
    except Exception:
        return None


def docker_available_cpus() -> int | None:
    """CPUs the Docker VM actually has (limited by .wslconfig)."""
    try:
        r = subprocess.run(["docker", "info", "--format", "{{.NCPU}}"],
                           capture_output=True, text=True, timeout=10, check=True)
        return int(r.stdout.strip())
    except Exception:
        return None
    

def system_ram_gb() -> float:
    return psutil.virtual_memory().total / 1024**3


def recommended_mem_gb(docker_ram_gb: float | None) -> int:
    """Memory limit for the container: 85 % of what Docker has (min. 4 GB)."""
    base = docker_ram_gb if docker_ram_gb else system_ram_gb() * 0.5
    return max(4, int(base * 0.85))


def estimate_needed_ram_gb(n_images: int, quality_factor: float = 1.5) -> float:
    """Rough rule of thumb: ~1-2 GB per 100 images at high quality."""
    return n_images / 100 * quality_factor


def wslconfig_hint() -> str:
    """Suggested .wslconfig content matching this machine."""
    mem = max(8, int(system_ram_gb() - 7))
    cpus = max(2, (os.cpu_count() or 4) - 2)
    return f"[wsl2]\nmemory={mem}GB\nprocessors={cpus}\nswap=0"


# ---------- Start / stop ----------

def _env(port: int, mem_gb: int, cpus: int, data_dir: str | None, tag: str) -> dict:
    """Environment variables read by docker-compose.yaml."""
    env = {**os.environ,
           "ODM_PORT": str(port),
           "ODM_MEM": f"{mem_gb}g",
           "ODM_CPUS": str(cpus),
           "ODM_TAG": tag}
    if data_dir:
        Path(data_dir).mkdir(parents=True, exist_ok=True)
        env["ODM_DATA_DIR"] = str(Path(data_dir).resolve())
    return env


def _run_compose(args: list[str], env: dict):
    """Run a docker compose command and raise an error that contains Docker's own message."""
    result = subprocess.run(
        ["docker", "compose", "-f", str(COMPOSE_FILE), *args],
        cwd=COMPOSE_FILE.parent,
        env=env,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "unknown docker error")


def start_nodeodm(port=3000, mem_gb=8, cpus=4, data_dir=None, tag="latest"):
    """Start the container (idempotent: no-op if already running)."""
    _run_compose(["up", "-d"], _env(port, mem_gb, cpus, data_dir, tag))


def stop_nodeodm(port=3000, mem_gb=8, cpus=4, data_dir=None, tag="latest"):
    """Stop and remove the container. Same env as start so compose can resolve variables."""
    _run_compose(["down"], _env(port, mem_gb, cpus, data_dir, tag))


# ---------- Config integration ----------

def _params_from_config() -> dict:
    """Build start/stop parameters from the odm config block."""
    cfg = get_config_odm()
    out_dir = load_config().get("paths", {}).get("out_dir")

    docker_ram = docker_available_ram_gb()
    docker_cpus = docker_available_cpus() or os.cpu_count() or 2
    mem = cfg["mem_gb"] or recommended_mem_gb(docker_ram)
    if docker_ram:
        mem = min(int(mem), max(1, int(docker_ram * 0.9)))
    cpus = max(1, min(int(cfg["cpus"]), docker_cpus))

    
    return {
        "port": int(cfg["port"]),
        "mem_gb": int(mem),
        "cpus": int(cpus),
        # Keep ODM task data next to the rest of the project
        "data_dir": str(Path(out_dir) / "odm_data") if out_dir else None,
        "tag": cfg["image_tag"],
    }



def wait_until(reachable: bool, host="localhost", port=3000, timeout_s=90) -> bool:
    """Poll until the node is (un)reachable; returns False on timeout."""
    end = time.time() + timeout_s
    while time.time() < end:
        if nodeodm_reachable(host, port) == reachable:
            return True
        time.sleep(1)
    return False


def start_from_config():
    params = _params_from_config()
    start_nodeodm(**params)
    wait_until(True, port=params["port"])


def stop_from_config():
    params = _params_from_config()
    stop_nodeodm(**params)
    wait_until(False, port=params["port"], timeout_s=30)


# ---------- Overall status for the GUI ----------

def get_status(mode: str = "local", host: str = "localhost", port: int = 3000) -> str:
    """Return: READY | NO_DOCKER | DOCKER_OFF | NODE_OFF | REMOTE_OFF"""
    if mode == "remote":
        return "READY" if nodeodm_reachable(host, port) else "REMOTE_OFF"
    if not docker_installed():
        return "NO_DOCKER"
    if not docker_running():
        return "DOCKER_OFF"
    return "READY" if nodeodm_reachable(host, port) else "NODE_OFF"