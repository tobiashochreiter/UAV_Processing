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