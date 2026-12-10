import cv2
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import sys
sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
from utils.file_handler import dir_to_paths


def find_qr_code(image_path):   
    #turn off warnings while reading
    cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)

    img = cv2.imread(image_path)
    if img is None:
        print(f"[Radiometry] Fehler beim Laden des Bildes: {image_path}")
        return None
        
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    
    # Optional: Kontrast leicht anheben, damit die QR-Finder-Patterns (die 3 Quadrate in den Ecken) 
    # sich besser von unruhigen Steinen abheben
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    gray_enhanced = clahe.apply(gray)
    
    qr_detector = cv2.QRCodeDetector()
    
    # REINE POSITIONS-ERKENNUNG (kein Decoding nötig!)
    # retval ist True/False, points enthält ein Array mit den 4 Eckpunkten [[x1, y1], [x2, y2], [x3, y3], [x4, y4]]
    retval, points = qr_detector.detect(gray_enhanced)
    
    if retval and points is not None and len(points) > 0:
        print(f"[Radiometry] QR-Code Geometrie erfolgreich gefunden!")
        
        # points[0] sind die 4 Ecken des QR-Codes
        marker_corners = points[0]
        return np.array(marker_corners)
    
    print("[Radiometry] QR-Code Geometrie konnte im Bild nicht gefunden werden.")
    return None


def detect_reflectance_panel(image_path: str):
    """
    Erkennt das Reflexionspanel rein über die QR-Code-Geometrie (Ecken-Detektion),
    ohne den Inhalt zu decodieren.
    """
    print(f"[Radiometry] Suche QR-Anker in: {image_path}")
    x_shift = 1.58
    y_shift = 0.14

    pts_qr = find_qr_code(image_path)

    if pts_qr is not None:
        x_vec = pts_qr[0] - pts_qr[1]  # pt1 - pt4
        y_vec = pts_qr[3] - pts_qr[0]  # pt2 - pt1

        shift_vector = (x_shift * x_vec) + (y_shift * y_vec)

        # 4. Alle Punkte auf einmal verschieben (Broadcasting)
        pts_pan = (pts_qr + shift_vector).astype(int)
        pts_qr = pts_qr.astype(int)

        return pts_pan, pts_qr

def plot_panel_detection(image_path,pts_pan,pts_qr):

    # OpenCV nutzt BGR, matplotlib erwartet RGB -> konvertieren
    img = cv2.imread(image_path)
    #img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    plt.figure(figsize=(8, 8))
    plt.imshow(img)

    # Hilfsfunktion, um ein geschlossenes Polygon zu zeichnen (Ecke 4 verbindet sich wieder mit Ecke 1)
    qr_closed = np.vstack([pts_qr, pts_qr[0]])
    pan_closed = np.vstack([pts_pan, pts_pan[0]])

    # QR-Code (z.B. in Blau) und Panel (z.B. in Rot) plotten
    plt.plot(qr_closed[:, 0], qr_closed[:, 1], 'b-o', linewidth=2, label="QR-Code Ecken")
    plt.plot(pan_closed[:, 0], pan_closed[:, 1], 'r-s', linewidth=2, label="Panel (pts_pan)")

    plt.legend()
    plt.title("Reflexionspanel Detektion")
    plt.axis("off")
    plt.show()




if __name__ == "__main__":
    dir = r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02\PANEL\after_DJI_202608261056_021"
    #path = r"C:\Users\tobia\Desktop\Uni\Masterarbeit\Testflug\Doesen_sorted_images\2026-08-26_Doesen-M3multispectral02\PANEL\after_DJI_202608261056_021\DJI_20260826105724_0001_MS_G.TIF"
    paths = dir_to_paths(dir)
    for path in paths:
        print(path)
        try:
            panel, qr = detect_reflectance_panel(path)
            plot_panel_detection(path,panel,qr)
        except: continue
    #print(panel)
    from core.radiometry.main import extract_panel_values, get_panel_corrections
    #val = extract_panel_values(path)
    #print (val)

    corr,irr = get_panel_corrections(dir)
    print(corr, irr)