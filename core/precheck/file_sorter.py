# -*- coding: utf-8 -*-
"""
file_sorter.py
==============
Backend module for scanning, validating, panel-matching and copying DJI Mavic 3M 
captures into a structured master thesis project format.
"""

import csv
import os
import re
import shutil
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from config.handler import update_config_path


FOLDER_RE = re.compile(r"^DJI_(\d{12})_(\d{3})(?:_(.+))?$")
FILE_RE = re.compile(r"^DJI_(\d{14})_(\d{4,})_(D|F|MS_G|MS_R|MS_RE|MS_NIR)\.(\w+)$", re.IGNORECASE)
MS_BANDS = {"MS_G", "MS_R", "MS_RE", "MS_NIR"}
FULL_SET = MS_BANDS | {"D"}
STILL_EXT = {"JPG", "JPEG", "TIF", "TIFF"}
RTK_EXT = {".mrk", ".obs", ".nav", ".bin"}


@dataclass
class Flight:
    path: Path
    session: str
    mission: str | None
    files: list = field(default_factory=list)     # (Path, size)
    subdirs: list = field(default_factory=list)
    caps: dict = field(default_factory=dict)      # index -> {"time", "suffixes"}

    @property
    def name(self):
        return self.path.name

    @property
    def start(self):
        return min((c["time"] for c in self.caps.values()), default=None)

    @property
    def end(self):
        return max((c["time"] for c in self.caps.values()), default=None)


def human(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def tstr(t):
    return f"{t:%H:%M:%S}" if t else "--:--:--"


def scan_flight(d: Path) -> Flight | None:
    m = FOLDER_RE.match(d.name)
    if not m:
        return None
    fl = Flight(path=d, session=m.group(1), mission=m.group(3))
    with os.scandir(d) as it:
        for e in sorted(it, key=lambda e: e.name):
            if e.is_dir(follow_symlinks=False):
                fl.subdirs.append(e.name)
                continue
            if not e.is_file(follow_symlinks=False):
                continue
            fl.files.append((Path(e.path), e.stat().st_size))
            fm = FILE_RE.match(e.name)
            if fm and fm.group(4).upper() in STILL_EXT:
                t = datetime.strptime(fm.group(1), "%Y%m%d%H%M%S")
                c = fl.caps.setdefault(int(fm.group(2)), {"time": t, "suffixes": set()})
                c["time"] = min(c["time"], t)
                c["suffixes"].add(fm.group(3).upper())
    return fl


def classify(fname: str, panel: bool, panel_include_rgb: bool, copy_f_jpg: bool, copy_previous_pos: bool):
    """Return (target subfolder or None, reason if skipped)."""
    ext = Path(fname).suffix.lower()
    fm = FILE_RE.match(fname)
    if fm:
        suf, kind = fm.group(3).upper(), fm.group(4).upper()
        if kind not in STILL_EXT:
            return None, "video / subtitle"
        if suf in MS_BANDS:
            return ("" if panel else "MS"), None
        if suf == "D":
            if panel and not panel_include_rgb:
                return None, "panel RGB (PANEL_INCLUDE_RGB=False)"
            return ("" if panel else "RGB"), None
        if suf == "F":
            if not copy_f_jpg:
                return None, "F.JPG index preview"
            return ("" if panel else "F"), None
    if panel:
        return None, "panel folder: not an image"
    if ext in RTK_EXT:
        return "RTK", None
    if ext == ".pos":
        return ("RTK/previous_pos", None) if copy_previous_pos else (None, "previous .pos result")
    return None, "unknown file type"


def count_mrk(flight: Flight):
    mrk = [p for p, _ in flight.files if p.suffix.lower() == ".mrk"]
    if not mrk:
        return None
    with open(mrk[0], "r", encoding="utf-8", errors="ignore") as fh:
        return sum(1 for line in fh if line.strip())


def copy_one(src: Path, dst: Path, size: int) -> str:
    if dst.exists() and dst.stat().st_size == size:
        return "exists"
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".part")
    shutil.copy2(src, tmp)
    if tmp.stat().st_size != size:
        tmp.unlink()
        raise IOError(f"size mismatch after copy ({tmp.stat().st_size} != {size})")
    os.replace(tmp, dst)
    return "copied"


def analyze_m3m_folder(
    raw_dir_str: str, 
    out_dir_str: str, 
    panel_window_min: float = 5.0, 
    panel_fallback_min: float = 15.0, 
    date_prefix: bool = True, 
    max_chunk_gap_min: float = 60.0, 
    panel_include_rgb: bool = True, 
    copy_f_jpg: bool = False, 
    copy_previous_pos: bool = False,
    space_margin_gb: float = 20.0
) -> dict:
    """
    SCHRITT 1: Precheck & Analyse.
    Scannt das Quellverzeichnis, führt Panel-Matching durch, prüft Integrität 
    und erstellt den Kopiermissionsplan ohne Schreibvorgänge.
    """
    raw, out = Path(raw_dir_str).resolve(), Path(out_dir_str).resolve()
    
    if not raw.is_dir():
        return {"status": "ERROR", "message": f"RAW_DIR not found: {raw}"}
    if out == raw or raw in out.parents or out in raw.parents:
        return {"status": "ERROR", "message": "RAW_DIR and OUT_DIR must not contain each other."}

    lines = []
    def emit(s=""):
        print(s)
        lines.append(s)

    # Scan flights & panels
    flights, foreign = [], []
    for e in sorted(raw.iterdir()):
        if e.is_dir():
            fl = scan_flight(e)
            if fl:
                flights.append(fl)
            else:
                foreign.append(e.name)
        else:
            foreign.append(e.name)

    missions = defaultdict(list)
    panels = []
    for fl in flights:
        if fl.mission:
            missions[fl.mission].append(fl)
        else:
            panels.append(fl)
    for chunks in missions.values():
        chunks.sort(key=lambda f: (f.start or datetime.max, f.name))

    def mission_dir(name):
        first = missions[name][0]
        t = first.start or datetime.strptime(first.session, "%Y%m%d%H%M")
        return out / (f"{t:%Y-%m-%d}_{name}" if date_prefix else name)

    # Panel matching
    window, fb_window = panel_window_min * 60, panel_fallback_min * 60
    cands = [p for p in panels if p.caps]
    picks = defaultdict(dict)

    def closest(c, side, limit):
        if side == "before":
            dists = [((c.start - p.end).total_seconds(), p) for p in cands]
        else:
            dists = [((p.start - c.end).total_seconds(), p) for p in cands]
        dists = [(d, p) for d, p in dists if 0 <= d <= limit]
        return min(dists, key=lambda x: x[0]) if dists else None

    for name, chunks in missions.items():
        for c in chunks:
            if c.start is None:
                continue
            found = {side: closest(c, side, window) for side in ("before", "after")}
            fallback = not any(found.values())
            if fallback:
                found = {side: closest(c, side, fb_window) for side in ("before", "after")}
            for side, hit in found.items():
                if hit is None:
                    continue
                d, p = hit
                entry = picks[name].setdefault(p.name, [p, []])
                entry[1].append((side, c, d / 60, fallback))

    assign = defaultdict(list)
    panel_rows, used = [], set()
    for name, chosen in picks.items():
        chunks = missions[name]
        for p, rel in chosen.values():
            if p.end <= chunks[0].start:
                label = "before"
            elif p.start >= chunks[-1].end:
                label = "after"
            else:
                label = "between"
            assign[name].append((p, label, rel))
            used.add(p.name)
            for side, c, minutes, fb in rel:
                panel_rows.append({
                    "panel_folder": p.name, "mission": name, "label": label,
                    "relation": side, "flight": c.name,
                    "panel_start": f"{p.start:%Y-%m-%d %H:%M:%S}",
                    "panel_end": f"{p.end:%Y-%m-%d %H:%M:%S}",
                    "offset_min": f"{minutes:.2f}", "fallback": fb,
                    "n_captures": len(p.caps)
                })
    unassigned = [(p, "no still images") for p in panels if not p.caps]
    unassigned += [(p, "not the closest panel folder of any flight") for p in cands if p.name not in used]

    # Build plan
    plan, skipped = [], Counter()
    skipped_examples = defaultdict(list)

    def skip(reason, path):
        skipped[reason] += 1
        if len(skipped_examples[reason]) < 3:
            skipped_examples[reason].append(str(path.relative_to(raw)))

    for name, chunks in missions.items():
        mdir = mission_dir(name)
        for c in chunks:
            for sub in c.subdirs:
                skip("subfolder inside flight folder (not copied)", c.path / sub)
            for src, size in c.files:
                sub, reason = classify(src.name, panel=False, panel_include_rgb=panel_include_rgb, copy_f_jpg=copy_f_jpg, copy_previous_pos=copy_previous_pos)
                if sub is None:
                    skip(reason, src)
                    continue
                plan.append({"src": src, "dst": mdir / c.name / sub / src.name, "size": size,
                             "mission": name, "flight": c.name, "role": sub})
        for p, label, _ in assign.get(name, []):
            for src, size in p.files:
                sub, reason = classify(src.name, panel=True, panel_include_rgb=panel_include_rgb, copy_f_jpg=copy_f_jpg, copy_previous_pos=copy_previous_pos)
                if sub is None:
                    skip(reason, src)
                    continue
                plan.append({"src": src, "dst": mdir / "PANEL" / f"{label}_{p.name}" / src.name,
                             "size": size, "mission": name, "flight": p.name, "role": "PANEL"})
    for p, _ in unassigned:
        for src, _ in p.files:
            skip("panel folder not matched to any flight", src)

    dups = [d for d, n in Counter(str(r["dst"]) for r in plan).items() if n > 1]
    if dups:
        return {"status": "ERROR", "message": f"Duplicate targets in plan, e.g. {dups[0]}"}

    # Generate Report Lines
    emit(f"Sort plan     : {raw}  ->  {out}")
    emit(f"Created       : {datetime.now():%Y-%m-%d %H:%M:%S}")
    emit(f"Flights       : {sum(len(c) for c in missions.values())} mission flights in {len(missions)} missions, {len(panels)} manual-capture folders")
    emit("=" * 110)
    
    warnings = []
    for name in sorted(missions, key=lambda n: missions[n][0].start or datetime.max):
        chunks = missions[name]
        mbytes = sum(r["size"] for r in plan if r["mission"] == name)
        emit(f"{mission_dir(name).name}   ({len(chunks)} flight{'s' if len(chunks)>1 else ''}, {sum(len(c.caps) for c in chunks)} captures, {human(mbytes)} to copy)")
        for i, c in enumerate(chunks, 1):
            combos = Counter(frozenset(v["suffixes"]) & FULL_SET for v in c.caps.values())
            incomplete = sum(n for k, n in combos.items() if k != FULL_SET)
            mrk = count_mrk(c)
            rtk = sorted({p.suffix.upper().lstrip(".") for p, _ in c.files if p.suffix.lower() in RTK_EXT})
            emit(f"    flight {i}  {c.name:<45} {tstr(c.start)}-{tstr(c.end)}  {len(c.caps):>4} captures  MRK lines {mrk if mrk is not None else '-':>4}  RTK: {' '.join(rtk) or '-'}")
            if incomplete:
                warnings.append(f"{c.name}: {incomplete} captures without full RGB+4MS set")
            if mrk is not None and mrk != len(c.caps):
                warnings.append(f"{c.name}: MRK has {mrk} lines but {len(c.caps)} captures")
            for ext in ("MRK", "OBS", "NAV", "BIN"):
                if ext not in rtk:
                    warnings.append(f"{c.name}: no .{ext.lower()} file")
            if i > 1 and c.start and chunks[i - 2].end:
                gap = (c.start - chunks[i - 2].end).total_seconds() / 60
                if gap > max_chunk_gap_min:
                    warnings.append(f"{name}: {gap:.0f} min between flight {i - 1} and {i} - really the same mission?")
        mp = assign.get(name, [])
        for p, label, rel in sorted(mp, key=lambda x: x[0].start):
            desc = ", ".join(f"{m:.1f} min {r} {c.name}{' [FALLBACK]' if fb else ''}" for r, c, m, fb in rel)
            if any(fb for *_, fb in rel):
                warnings.append(f"{name}: panel {p.name} used as fallback (no panel within {panel_window_min:g} min)")
            emit(f"    panel  {label:<8} {p.name:<36} {tstr(p.start)}-{tstr(p.end)}  {len(p.caps):>3} captures  ({desc})")
        labels = {label for _, label, _ in mp}
        for side in ("before", "after"):
            if side not in labels:
                emit(f"    panel  {side:<8} -- none --")
                warnings.append(f"{name}: no panel folder {side} the mission")
        emit()

    total = sum(r["size"] for r in plan)
    todo = sum(r["size"] for r in plan if not (r["dst"].exists() and r["dst"].stat().st_size == r["size"]))
    free = shutil.disk_usage(out).free
    enough = todo <= free - space_margin_gb * 1024 ** 3
    if not enough:
        warnings.append(f"NOT ENOUGH SPACE on target drive (margin {space_margin_gb} GB)")

    return {
        "status": "SUCCESS",
        "plan": plan,
        "panel_rows": panel_rows,
        "warnings": warnings,
        "report_lines": lines,
        "total_files": len(plan),
        "total_size_bytes": total,
        "todo_size_bytes": todo,
        "enough_space": enough
    }


def execute_m3m_copy(plan: list, out_dir_str: str) -> dict:
    """
    SCHRITT 2: Echter Kopiervorgang.
    Nimmt den Plan aus Schritt 1 und kopiert die Dateien sicher ab.
    """
    out = Path(out_dir_str).resolve()
    logdir = out / "_sort_logs"
    logdir.mkdir(parents=True, exist_ok=True)


    log_rows, errors = [], 0
       
    for k, r in enumerate(plan, 1):
        src, dst, size = r["src"], r["dst"], r["size"]
        try:
            status = copy_one(src, dst, size)
        except Exception as exc:
            status, errors = f"ERROR: {exc}", errors + 1
        log_rows.append({"status": status, "src": str(src), "dst": str(dst), "size": size})


    # Logs schreiben
    with open(logdir / "copy_log.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["status", "size", "src", "dst"])
        w.writeheader()
        w.writerows(log_rows)

    c = Counter(r["status"].split(":")[0] for r in log_rows)

    # --- AUTOMATISCHES SPEICHERN IN DIE CONFIG.YAML ---
    if errors == 0:
        update_config_path("out_dir", str(out))

        # Ordnerstruktur dynamisch aufbauen und in settings.yaml unter 'missions' speichern
        missions_dict = {}
        
        for r in plan:
            mission = r["mission"]
            flight = r["flight"]
            role = r["role"]
            dst_path = r["dst"]
            
            if mission not in missions_dict:
                missions_dict[mission] = {"flights": {}}
                
            if flight not in missions_dict[mission]["flights"]:
                missions_dict[mission]["flights"][flight] = {}
                
            # Jeweilige Verzeichnisse (RGB, MS, RTK) erfassen
            if role in ["RGB", "MS", "RTK"]:
                missions_dict[mission]["flights"][flight][f"{role.lower()}_dir"] = str(dst_path.parent)
            elif role == "PANEL":
                if "panels" not in missions_dict[mission]:
                    missions_dict[mission]["panels"] = []
                panel_path = str(dst_path.parent)
                if panel_path not in missions_dict[mission]["panels"]:
                    missions_dict[mission]["panels"].append(panel_path)

        update_config_path("missions", missions_dict)            

        

    return {
        "status": "SUCCESS" if errors == 0 else "WARNING",
        "copied": c.get('copied', 0),
        "exists": c.get('exists', 0),
        "errors": errors,
        "logdir": str(logdir)
    }