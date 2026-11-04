
import pandas as pd

def read_mrk_file(mrk_file_path: str) -> pd.DataFrame:
    """Read a .MRK file and return a pandas DataFrame."""
    data_mrk = []
    with open(mrk_file_path, "r", encoding="utf-8") as mrk_file:
        for line in mrk_file:
            cleaned_line = (
                line.replace(",", " ").replace("[", " ").replace("]", " ")
            )
            values = cleaned_line.split()

            row = {
                "image_id": int(values[0]),
                "gps_sec": float(values[1]),
                "gps_week": int(values[2]),
                "offset_n": float(values[3]),  # -35,N
                "offset_e": float(values[5]),  # -12,E
                "offset_v": float(values[7]),  # 82,V
                "lat": float(values[9]),  # 46.98801776,Lat
                "lon": float(values[11]),  # 13.28015152,Lon
                "ellh": float(values[13]),  # 2487.894,Ellh
                "std_lat": float(values[15]),  # standard deviation N/Lat
                "std_lon": float(values[16]),  # standard deviation E/Lon
                "std_h": float(values[17]),  # standard deviation H
                "quality": int(values[18]),  # 50,Q
            }
            data_mrk.append(row)
    mrk_df = pd.DataFrame(data_mrk)
    return mrk_df



def read_pos_file(pos_file_path: str) -> pd.DataFrame:
    """"""
    header_idx = None
    columns = []
    with open(pos_file_path, "r", encoding="utf-8") as pos_file:
        for idx, line in enumerate(pos_file):
            if "latitude(deg)" in line:
                header_line = line.strip().replace("%", "").strip()
                columns = header_line.split()
                header_idx = idx
                break
    pos_df = pd.read_csv(pos_file_path, sep=r"\s+", skiprows=header_idx + 1, header=None)
    if "GPST" in columns:
        gpst_index = columns.index("GPST")
        columns[gpst_index] = "GPST_week"
        columns.insert(gpst_index + 1, "GPST_sec")
    pos_df.columns = columns
    return pos_df



if __name__ == "__main__":
    pos_file = r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02\DJI_202608261030_020_Doesen-M3multispectral02\RTK\DJI_202608261030_020_Doesen-M3multispectral02_PPKOBS_ppk.pos"
    mrk_file = r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02\DJI_202608261030_020_Doesen-M3multispectral02\RTK\DJI_202608261030_020_Doesen-M3multispectral02_Timestamp.MRK"
    
    mrk_df = read_mrk_file(mrk_file)
    print(f"MRK DataFrame:\n{mrk_df.head()}")

    pos_df = read_pos_file(pos_file)
    print(f"POS DataFrame:\n{pos_df.head()}")