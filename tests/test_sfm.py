import shutil
from pathlib import Path
from utils.file_handler import dir_to_paths

def make_test_subset(src_dirs, dst_dir, first_id, last_id):
    """Copy all files of captures first_id..last_id into dst_dir."""
    import re
    cap_re = re.compile(r"_(\d{4,})_[A-Z_]+\.\w+$", re.IGNORECASE)
    dst = Path(dst_dir)
    dst.mkdir(parents=True, exist_ok=True)
    n = 0
    for d in src_dirs:
        for p in dir_to_paths(d):
            m = cap_re.search(p.name)
            if m and first_id <= int(m.group(1)) <= last_id:
                shutil.copy2(p, dst / p.name)
                n += 1
    return n


if __name__ =="__main__":
    rgb_dir = ""
    ms_dir = ""
    out_dir = ""
    make_test_subset([rgb_dir, ms_dir], out_dir, 100, 130)