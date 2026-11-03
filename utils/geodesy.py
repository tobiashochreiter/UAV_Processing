"""
Geodetic helper functions for coordinate transformations.
"""


import math


def geodetic_to_ecef(lat_deg, lon_deg, h_m):
    """Rechnet Latitude, Longitude, Höhe in ECEF (X, Y, Z) um (WGS84)."""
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