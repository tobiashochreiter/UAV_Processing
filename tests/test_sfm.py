import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))
import shutil
import rasterio
from utils.file_handler import dir_to_paths
from utils.raster import build_overviews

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

def check_orthofoto(path):
    """Check the metadata of the orthofoto."""

    with rasterio.open(path) as src:
        print("count:      ", src.count)
        print("dtypes:     ", src.dtypes)
        print("Max Val:    ",src.read(1).max())
        print("crs:        ", src.crs)
        print("res:        ", src.res)
        print("nodata:     ", src.nodata)
        print("descriptions:", src.descriptions)
        print("colorinterp:", src.colorinterp)
        print("tags:       ", src.tags())
        for i in range(1, src.count + 1):
            print(i, src.tags(i))

if __name__ =="__main__":
    test_uuid = "8d118af1-1851-4de3-9301-9008adf3e34b"
    test_ortho =  fr"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\odm_runs\{test_uuid}\results\odm_orthophoto\odm_orthophoto.tif"
    build_overviews(test_ortho)
    #check_orthofoto(test_ortho)


    #import rasterio
    #with rasterio.open(test_ortho) as ds:
    #    print(ds.overviews(1)) 

    #rgb_dir = ""
    #ms_dir = ""
    #out_dir = ""
    #make_test_subset([rgb_dir, ms_dir], out_dir, 100, 130)