import cv2
import numpy as np

"""
Modul 3: Radiometrische Kalibrierung
- Erkennt automatisch das Reflectance Panel vor/nach dem Flug
- Liest Sun-Sensor-Metadaten (Solar Irradiance) aus XMP
- Berechnet Kalibrierungsfaktoren für Reflexionswerte
"""

def detect_reflectance_panel(image_path: str):
    """Detects the grey reflectance surface in an image."""
    print(f"[Radiometry] Searching Panel in: {image_path}")
    # TODO: Target-Erkennung (z.B. ARuco oder Thresholding)
    img = cv2.imread(image_path)
    if img is None:
        print(f"[Radiometry] Error: Could not load image {image_path}")
        return None
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


    # ---------------------------------------------------------
    # 1. Methode: ArUco-Marker-Erkennung (Standard bei DJI-Panels)
    # ---------------------------------------------------------
    try:
        # DJI nutzt standardmäßig oft 4x4 oder 5x5 ArUco-Dictionaries
        aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
        parameters = cv2.aruco.DetectorParameters()
        
        # Kompatibilität für verschiedene OpenCV-Versionen (v4.7+ nutzt ArucoDetector)
        if hasattr(cv2.aruco, "ArucoDetector"):
            detector = cv2.aruco.ArucoDetector(aruco_dict, parameters)
            corners, ids, rejected = detector.detectMarkers(gray)
        else:
            corners, ids, rejected = cv2.aruco.detectMarkers(gray, aruco_dict, parameters=parameters)
            
        if ids is not None and len(ids) > 0:
            print(f"[Radiometry] ArUco marker(s) found! IDs: {ids.flatten()}")
            
            # Nimm den ersten gefundenen Marker als Ankerpunkt
            marker_corners = corners[0][0]
            
            # Berechne den Mittelpunkt des Markers
            center = marker_corners.mean(axis=0)
            
            return {
                "method": "aruco",
                "center": (int(center[0]), int(center[1])),
                "marker_corners": marker_corners.tolist(),
                # Optional: Definiere eine Bounding Box um den Marker herum als Panel-Region
                "bbox": cv2.boundingRect(marker_corners.astype(int))
            }
    except Exception as e:
        print(f"[Radiometry] ArUco detection skipped/failed: {e}")

    # ---------------------------------------------------------
    # 2. Methode: Fallback über Schwellenwert & Konturen (Geometrie)
    # ---------------------------------------------------------
    print("[Radiometry] ArUco not found. Trying contour/threshold fallback...")
    
    # Adaptives Thresholding oder Kantenerkennung, um das quadratische Panel zu finden
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    _, thresh = cv2.threshold(blurred, 60, 240, cv2.THRESH_BINARY)
    
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    for cnt in sorted(contours, key=cv2.contourArea, reverse=True):
        area = cv2.contourArea(cnt)
        if area > 2000:  # Mindestfläche für das Panel in Pixeln
            peri = cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
            
            # Suche nach viereckigen Objekten (Quadranten des Panels)
            if len(approx) == 4:
                x, y, w, h = cv2.boundingRect(approx)
                aspect_ratio = float(w) / h
                
                # Panel ist quadratisch (Aspect Ratio nahe 1.0)
                if 0.8 <= aspect_ratio <= 1.2:
                    print(f"[Radiometry] Potential panel contour found with area {area}")
                    return {
                        "method": "contour",
                        "center": (int(x + w / 2), int(y + h / 2)),
                        "bbox": (x, y, w, h)
                    }

    print("[Radiometry] Warning: No reflectance panel detected.")
    return None




def apply_sun_sensor_correction(image_metadata: dict):
    """Gleicht Lichtschwankungen während des Fluges via Sun Sensor aus."""
    print("[Radiometry] Berechne Sun-Sensor-Korrektur...")
    pass
