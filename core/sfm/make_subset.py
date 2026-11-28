"""One-off helper: copy captures first_id..last_id into a test folder."""
import re
import shutil
from pathlib import Path
import sys
sys.path.append(str(Path(__file__).resolve().parent.parent.parent))

from utils.file_handler import dir_to_paths

CAP_RE = re.compile(r"_(\d{4,})_[A-Z_]+\.\w+$", re.IGNORECASE)


def make_test_subset(src_dirs: list[str], dst_dir: str, first_id: int, last_id: int) -> int:
    """Copy all files of captures first_id..last_id into dst_dir. Returns number of files."""
    dst = Path(dst_dir)
    dst.mkdir(parents=True, exist_ok=True)
    n = 0
    for d in src_dirs:
        for p in dir_to_paths(d):
            m = CAP_RE.search(p.name)
            if m and first_id <= int(m.group(1)) <= last_id:
                shutil.copy2(p, dst / p.name)
                n += 1
    return n


if __name__ == "__main__":
    rgb = [r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02\DJI_202608261030_020_Doesen-M3multispectral02\RGB",
    r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02\DJI_202608261030_020_Doesen-M3multispectral02\MS"]
    out = r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\test_subset_ms"
    print(make_test_subset(rgb, out, 100, 130), "files copied")