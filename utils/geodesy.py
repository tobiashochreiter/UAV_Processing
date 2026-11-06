"""
Geodetic helper functions for coordinate transformations.
"""
import math
from shapely import distance


def geodetic_to_ecef(lat_deg, lon_deg, h_m):
    """Calculates ECEF coordinates (X, Y, Z) from geodetic coordinates (Latitude, Longitude, Height) using WGS84."""
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    
    a = 6378137.0         # WGS84 Semi-major axis
    f = 1.0 / 298.257223563
    e2 = 2 * f - f**2     # First eccentricity squared
    
    N = a / math.sqrt(1 - e2 * math.sin(lat)**2)
    
    X = (N + h_m) * math.cos(lat) * math.cos(lon)
    Y = (N + h_m) * math.cos(lat) * math.sin(lon)
    Z = (N * (1 - e2) + h_m) * math.sin(lat)
    return X, Y, Z


def ecef_to_geodetic(X, Y, Z):
    """Calculates geodetic coordinates (Latitude, Longitude, Height) from ECEF coordinates (X, Y, Z) using WGS84."""
    a = 6378137.0         # WGS84 Semi-major axis
    f = 1.0 / 298.257223563
    e2 = 2 * f - f**2     # First eccentricity squared
    
    lon = math.atan2(Y, X)
    
    p = math.sqrt(X**2 + Y**2)
    lat = math.atan2(Z, p * (1 - e2))  # Initial guess
    
    for _ in range(5):  # Iterate to improve accuracy
        N = a / math.sqrt(1 - e2 * math.sin(lat)**2)
        h = p / math.cos(lat) - N
        lat = math.atan2(Z + e2 * N * math.sin(lat), p)
    
    return math.degrees(lat), math.degrees(lon), h


def geodetic_distance(lat1_deg, lon1_deg, lat2_deg, lon2_deg, h1_m=0, h2_m=0):
    """Calculates the distance between two geodetic points (Haversine formula)."""
    R = 6371000  # Earth radius in meters
    lat1 = math.radians(lat1_deg)
    lon1 = math.radians(lon1_deg)
    lat2 = math.radians(lat2_deg)
    lon2 = math.radians(lon2_deg)

    dlat = lat2 - lat1
    dlon = lon2 - lon1
    dh = h2_m - h1_m

    a = math.sin(dlat / 2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    horizontal_distance = R * c
    distance = math.sqrt(horizontal_distance**2 + dh**2)

    return distance


def add_offset_to_geodetic(lat_deg, lon_deg, h_m, offset_north_m=0, offset_east_m=0, offset_down_m=0):
    """
    Adds offsets in meters to geodetic coordinates (Latitude, Longitude, Height).
    
    Args:
        lat_deg (float): Latitude in degrees.
        lon_deg (float): Longitude in degrees.
        h_m (float): Height in meters.
        offset_north_m (float): Offset to add in the north direction (meters).
        offset_east_m (float): Offset to add in the east direction (meters).
        offset_down_m (float): Offset to add in the down direction (meters).
    
    Returns:
        tuple: New geodetic coordinates (lat_deg, lon_deg, h_m) after applying offsets.
    """
    # Convert geodetic to ECEF
    X, Y, Z = geodetic_to_ecef(lat_deg, lon_deg, h_m)
    
    # Calculate ECEF offsets
    lat_rad = math.radians(lat_deg)
    lon_rad = math.radians(lon_deg)
    
    dX = -offset_north_m * math.sin(lat_rad) * math.cos(lon_rad) - offset_east_m * math.sin(lon_rad) - offset_down_m * math.cos(lat_rad) * math.cos(lon_rad)
    dY = -offset_north_m * math.sin(lat_rad) * math.sin(lon_rad) + offset_east_m * math.cos(lon_rad) - offset_down_m * math.cos(lat_rad) * math.sin(lon_rad)
    dZ = offset_north_m * math.cos(lat_rad) - offset_down_m * math.sin(lat_rad)
    
    # New ECEF coordinates
    new_X = X + dX
    new_Y = Y + dY
    new_Z = Z + dZ
    
    # Convert back to geodetic
    new_lat_deg, new_lon_deg, new_h_m = ecef_to_geodetic(new_X, new_Y, new_Z)
    
    return new_lat_deg, new_lon_deg, new_h_m