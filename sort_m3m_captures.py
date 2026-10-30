# -*- coding: utf-8 -*-
"""
sort_m3m_captures.py
====================
Copy DJI Mavic 3M captures from the original field folders into a clean
per-mission structure. The originals are only read - never moved, renamed
or modified. Already copied files (same size) are skipped, so an
interrupted run can simply be restarted.

Input (RAW_DIR, one level of DJI folders)
-----------------------------------------
  DJI_<yyyymmddhhmm>_<nnn>_<mission name>   mission flight (one per battery)
  DJI_<yyyymmddhhmm>_<nnn>                  manual captures -> reflectance panel candidates

Output (OUT_DIR)
----------------
  2026-07-18_65-M3multispectral08/
      DJI_202607181547_009/            one subfolder per flight/battery (= later chunk)
          RGB/   *_D.JPG
          MS/    *_MS_G / _MS_R / _MS_RE / _MS_NIR .TIF
          RTK/   *.MRK  *.obs  *.nav  *.bin
      DJI_202607181600_011/
          ...
      PANEL/
          before_DJI_202607181547_008/     panel shots (MS bands + RGB)
          between_DJI_202607181547_010/    between two batteries of the same mission
          after_DJI_...                    after the last flight
  _sort_logs/
      report.txt   overview per mission, warnings, skipped files
      plan.csv     every planned copy (source, target, size, role)
      panels.csv   panel folder <-> mission/flight assignment with time offsets
      copy_log.csv result per file (only when DRY_RUN = False)

Panel matching uses the capture times in the image file names (more exact
than the folder name, which is the power-on time). For every flight only the
closest manual-capture folder before its first capture and the closest one
after its last capture are taken (max. PANEL_WINDOW_MIN minutes). Only if a
flight has no panel folder within PANEL_WINDOW_MIN on either side, the window
is widened to PANEL_FALLBACK_MIN and the result is marked as fallback. A single-flight mission therefore gets at
most one 'before' and one 'after' panel folder; with several batteries the
folders between the flights are labelled 'between'.
"""

#%% ======================= USER CONFIG ===================================
RAW_DIR = r"D:\Harald\Groenland\field_2026\M3M"      # originals (read only)
OUT_DIR = r"D:\Harald\Groenland\M3M_sorted_raw"      # new sorted copy

DRY_RUN = False             # True: only plan + report, nothing is copied
PANEL_WINDOW_MIN = 5.0      # normal max. minutes between panel folder and flight
PANEL_FALLBACK_MIN = 15.0   # only if a flight has NO panel within PANEL_WINDOW_MIN at all
DATE_PREFIX = True          # mission folder "2026-07-18_<mission>"
MAX_CHUNK_GAP_MIN = 60.0    # flights of one mission further apart -> warning

PANEL_INCLUDE_RGB = True    # copy *_D.JPG of panel folders as well
COPY_F_JPG = False          # *_F.JPG = in-camera index preview (e.g. NDVI), not needed
COPY_PREVIOUS_POS = False   # Emlid .pos results from field processing -> RTK/previous_pos
SPACE_MARGIN_GB = 20        # keep at least this much free on the target drive

#%% ======================= CODE ==========================================
import csv
import os
import re
import shutil
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

try:
    from tqdm import tqdm
except ImportError:          # runs without tqdm, just without progress bar
    tqdm = None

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


def classify(fname: str, panel: bool):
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
            if panel and not PANEL_INCLUDE_RGB:
                return None, "panel RGB (PANEL_INCLUDE_RGB=False)"
            return ("" if panel else "RGB"), None
        if suf == "F":
            if not COPY_F_JPG:
                return None, "F.JPG index preview"
            return ("" if panel else "F"), None
    if panel:
        return None, "panel folder: not an image"
    if ext in RTK_EXT:
        return "RTK", None
    if ext == ".pos":
        return ("RTK/previous_pos", None) if COPY_PREVIOUS_POS else (None, "previous .pos result")
    return None, "unknown file type"


def count_mrk(flight: Flight):
    mrk = [p for p, _ in flight.files if p.suffix.lower() == ".mrk"]
    if not mrk:
        return None
    with open(mrk[0], "r", encoding="utf-8", errors="ignore") as fh:   # read only
        return sum(1 for line in fh if line.strip())


def copy_one(src: Path, dst: Path, size: int) -> str:
    if dst.exists() and dst.stat().st_size == size:
        return "exists"
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".part")
    shutil.copy2(src, tmp)                     # source opened read-only
    if tmp.stat().st_size != size:
        tmp.unlink()
        raise IOError(f"size mismatch after copy ({tmp.stat().st_size} != {size})")
    os.replace(tmp, dst)
    return "copied"


def main():
    raw, out = Path(RAW_DIR).resolve(), Path(OUT_DIR).resolve()
    if not raw.is_dir():
        sys.exit(f"RAW_DIR not found: {raw}")
    if out == raw or raw in out.parents or out in raw.parents:
        sys.exit("RAW_DIR and OUT_DIR must not contain each other.")
    logdir = out / "_sort_logs"
    logdir.mkdir(parents=True, exist_ok=True)

    lines = []

    def emit(s=""):
        print(s)
        lines.append(s)

    # ---------------------------------------------------------- scan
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
        return out / (f"{t:%Y-%m-%d}_{name}" if DATE_PREFIX else name)

    # ---------------------------------------------------------- panel matching
    # For every flight: take only the CLOSEST panel folder before its first
    # capture and the CLOSEST one after its last capture, each within
    # PANEL_WINDOW_MIN. Only if the flight has NO panel within PANEL_WINDOW_MIN
    # on either side, the window is widened to PANEL_FALLBACK_MIN and the
    # closest folders found are flagged as fallback.
    window, fb_window = PANEL_WINDOW_MIN * 60, PANEL_FALLBACK_MIN * 60
    cands = [p for p in panels if p.caps]
    picks = defaultdict(dict)          # mission -> {panel name: [panel, [(side, flight, min, fallback)]]}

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

    assign = defaultdict(list)         # mission -> [(panel flight, label, relations)]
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
                panel_rows.append({"panel_folder": p.name, "mission": name, "label": label,
                                   "relation": side, "flight": c.name,
                                   "panel_start": f"{p.start:%Y-%m-%d %H:%M:%S}",
                                   "panel_end": f"{p.end:%Y-%m-%d %H:%M:%S}",
                                   "offset_min": f"{minutes:.2f}", "fallback": fb,
                                   "n_captures": len(p.caps)})
    unassigned = [(p, "no still images") for p in panels if not p.caps]
    unassigned += [(p, "not the closest panel folder of any flight") for p in cands
                   if p.name not in used]

    # ---------------------------------------------------------- build plan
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
                sub, reason = classify(src.name, panel=False)
                if sub is None:
                    skip(reason, src)
                    continue
                plan.append({"src": src, "dst": mdir / c.name / sub / src.name, "size": size,
                             "mission": name, "flight": c.name, "role": sub})
        for p, label, _ in assign.get(name, []):
            for src, size in p.files:
                sub, reason = classify(src.name, panel=True)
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
        sys.exit(f"Duplicate targets in plan, e.g. {dups[0]} - aborting.")

    # ---------------------------------------------------------- report
    emit(f"Sort plan     : {raw}  ->  {out}")
    emit(f"Created       : {datetime.now():%Y-%m-%d %H:%M:%S}   DRY_RUN={DRY_RUN}")
    emit(f"Flights       : {sum(len(c) for c in missions.values())} mission flights in "
         f"{len(missions)} missions, {len(panels)} manual-capture folders")
    emit("=" * 110)
    warnings = []
    for name in sorted(missions, key=lambda n: missions[n][0].start or datetime.max):
        chunks = missions[name]
        mbytes = sum(r["size"] for r in plan if r["mission"] == name)
        emit(f"{mission_dir(name).name}   ({len(chunks)} flight{'s' if len(chunks) > 1 else ''}, "
             f"{sum(len(c.caps) for c in chunks)} captures, {human(mbytes)} to copy)")
        for i, c in enumerate(chunks, 1):
            combos = Counter(frozenset(v["suffixes"]) & FULL_SET for v in c.caps.values())
            incomplete = sum(n for k, n in combos.items() if k != FULL_SET)
            mrk = count_mrk(c)
            rtk = sorted({p.suffix.upper().lstrip(".") for p, _ in c.files if p.suffix.lower() in RTK_EXT})
            emit(f"    flight {i}  {c.name:<45} {tstr(c.start)}-{tstr(c.end)}  "
                 f"{len(c.caps):>4} captures  MRK lines {mrk if mrk is not None else '-':>4}  "
                 f"RTK: {' '.join(rtk) or '-'}")
            if incomplete:
                warnings.append(f"{c.name}: {incomplete} captures without full RGB+4MS set")
            if mrk is not None and mrk != len(c.caps):
                warnings.append(f"{c.name}: MRK has {mrk} lines but {len(c.caps)} captures")
            for ext in ("MRK", "OBS", "NAV", "BIN"):
                if ext not in rtk:
                    warnings.append(f"{c.name}: no .{ext.lower()} file")
            if i > 1 and c.start and chunks[i - 2].end:
                gap = (c.start - chunks[i - 2].end).total_seconds() / 60
                if gap > MAX_CHUNK_GAP_MIN:
                    warnings.append(f"{name}: {gap:.0f} min between flight {i - 1} and {i} - "
                                    f"really the same mission?")
        mp = assign.get(name, [])
        for p, label, rel in sorted(mp, key=lambda x: x[0].start):
            desc = ", ".join(f"{m:.1f} min {r} {c.name}{' [FALLBACK]' if fb else ''}"
                             for r, c, m, fb in rel)
            if any(fb for *_, fb in rel):
                warnings.append(f"{name}: panel {p.name} used as fallback "
                                f"(no panel within {PANEL_WINDOW_MIN:g} min of the flight)")
            emit(f"    panel  {label:<8} {p.name:<36} {tstr(p.start)}-{tstr(p.end)}  "
                 f"{len(p.caps):>3} captures  ({desc})")
        labels = {label for _, label, _ in mp}
        for side in ("before", "after"):
            if side not in labels:
                emit(f"    panel  {side:<8} -- none --")
                warnings.append(f"{name}: no panel folder {side} the mission")
        emit()

    emit("=" * 110)
    emit("Manual-capture folders NOT assigned to any mission:")
    for p, why in unassigned:
        emit(f"    {p.name:<36} {tstr(p.start)}-{tstr(p.end)}  {len(p.caps):>3} captures  ({why})")
    if not unassigned:
        emit("    none")
    if foreign:
        emit("Ignored entries in RAW_DIR (no DJI flight folder): " + ", ".join(foreign))
    emit()
    emit("Skipped files (not copied):")
    for reason, n in skipped.most_common():
        emit(f"    {n:>6}  {reason:<45} e.g. {skipped_examples[reason][0]}")
    emit()
    emit("Warnings:")
    for w in warnings or ["none"]:
        emit(f"    {w}")
    emit()

    total = sum(r["size"] for r in plan)
    todo = sum(r["size"] for r in plan
               if not (r["dst"].exists() and r["dst"].stat().st_size == r["size"]))
    free = shutil.disk_usage(out).free
    emit(f"Plan: {len(plan)} files, {human(total)} total, {human(todo)} still to copy, "
         f"{human(free)} free on target drive")
    enough = todo <= free - SPACE_MARGIN_GB * 1024 ** 3
    if not enough:
        emit(f"!! NOT ENOUGH SPACE (margin {SPACE_MARGIN_GB} GB)")

    # ---------------------------------------------------------- write logs
    with open(logdir / "plan.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["mission", "flight", "role", "size", "src", "dst"])
        w.writeheader()
        for r in plan:
            w.writerow({k: str(r[k]) for k in w.fieldnames})
    with open(logdir / "panels.csv", "w", newline="", encoding="utf-8") as fh:
        fields = ["panel_folder", "mission", "label", "relation", "flight",
                  "panel_start", "panel_end", "offset_min", "fallback", "n_captures"]
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(panel_rows)
    (logdir / "report.txt").write_text("\n".join(lines), encoding="utf-8")
    print(f"\nLogs written to {logdir}")

    if DRY_RUN:
        print("DRY_RUN = True -> nothing copied. Check report.txt, then set DRY_RUN = False.")
        return
    if not enough:
        sys.exit("Stopped: not enough free space on the target drive.")

    # ---------------------------------------------------------- copy
    log_rows, errors = [], 0
    bar = tqdm(total=total, unit="B", unit_scale=True, unit_divisor=1024) if tqdm else None
    for k, r in enumerate(plan, 1):
        src, dst = r["src"], r["dst"]
        assert raw in src.parents and out in dst.parents
        try:
            status = copy_one(src, dst, r["size"])
        except Exception as exc:          # keep going, report at the end
            status, errors = f"ERROR: {exc}", errors + 1
        log_rows.append({"status": status, "src": str(src), "dst": str(dst), "size": r["size"]})
        if bar:
            bar.update(r["size"])
        elif k % 500 == 0:
            print(f"  {k}/{len(plan)} files")
    if bar:
        bar.close()
    with open(logdir / "copy_log.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["status", "size", "src", "dst"])
        w.writeheader()
        w.writerows(log_rows)
    c = Counter(r["status"].split(":")[0] for r in log_rows)
    print(f"\nDone: {c.get('copied', 0)} copied, {c.get('exists', 0)} already present, {errors} errors"
          f" -> see {logdir / 'copy_log.csv'}")


if __name__ == "__main__":
    main()
