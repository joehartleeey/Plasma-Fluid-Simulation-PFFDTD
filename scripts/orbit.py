#!/usr/bin/env python3
"""Compute min, max, and median altitude of an orbit from pretty-printed JSON.

Supports Celestrak OMM mean elements (object or list) and TLE-line JSON.
Optional keys: "duration_hours" (default 24), "step_seconds" (default 30),
"start_utc" (ISO string; OMM defaults to its own EPOCH).
Usage: python orbit_altitudes.py orbit.json
"""

import datetime as dt
import json
import math
import statistics
import sys

from skyfield.api import EarthSatellite, load
from sgp4.api import Satrec, WGS72, jday

TLE_KEY_PAIRS = [("tle1", "tle2"), ("line1", "line2"), ("tle_line1", "tle_line2")]
XPDOTP = 1440.0 / (2.0 * math.pi)
SGP4_EPOCH_JD_OFFSET = 2433281.5
DEFAULT_DURATION_HOURS = 24.0
DEFAULT_STEP_SECONDS = 30.0
DEFAULT_START_KEY = "start_utc"


def satellite_from_omm(obj, ts):
    epoch = dt.datetime.fromisoformat(obj["EPOCH"])
    jd, fr = jday(
        epoch.year, epoch.month, epoch.day,
        epoch.hour, epoch.minute, epoch.second + epoch.microsecond * 1e-6,
    )
    satrec = Satrec()
    satrec.sgp4init(
        WGS72,
        "i",
        int(obj["NORAD_CAT_ID"]),
        jd + fr - SGP4_EPOCH_JD_OFFSET,
        float(obj.get("BSTAR", 0.0)),
        float(obj.get("MEAN_MOTION_DOT", 0.0)) / (XPDOTP * 1440.0),
        float(obj.get("MEAN_MOTION_DDOT", 0.0)) / (XPDOTP * 1440.0 * 1440.0),
        float(obj["ECCENTRICITY"]),
        math.radians(float(obj["ARG_OF_PERICENTER"])),
        math.radians(float(obj["INCLINATION"])),
        math.radians(float(obj["MEAN_ANOMALY"])),
        float(obj["MEAN_MOTION"]) / XPDOTP,
        math.radians(float(obj["RA_OF_ASC_NODE"])),
    )
    name = obj.get("OBJECT_NAME", obj.get("OBJECT_ID", "satellite"))
    return EarthSatellite.from_satrec(satrec, ts), name


def satellite_from_tle(data, ts):
    for key1, key2 in TLE_KEY_PAIRS:
        if key1 in data and key2 in data:
            sat = EarthSatellite(str(data[key1]), str(data[key2]), data.get("name", "satellite"), ts)
            return sat, sat.name
    return None, None


def load_orbit(path, ts):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, list):
        if not data:
            raise ValueError("JSON list is empty")
        data = data[0]
    if not isinstance(data, dict):
        raise ValueError("JSON must be an object (or list of objects) with orbit fields")

    if "EPOCH" in data:
        data.setdefault("start_utc", data["EPOCH"])
        sat, name = satellite_from_omm(data, ts)
        return sat, name, data

    sat, name = satellite_from_tle(data, ts)
    if sat is not None:
        return sat, name, data
    raise ValueError("JSON must contain OMM elements (EPOCH, MEAN_MOTION, ...) or TLE lines")


def sample_times(data, ts):
    start = ts.now().utc_datetime()
    if DEFAULT_START_KEY in data:
        start = dt.datetime.fromisoformat(data[DEFAULT_START_KEY])
    if start.tzinfo is None:
        start = start.replace(tzinfo=dt.timezone.utc)

    duration_hours = float(data.get("duration_hours", DEFAULT_DURATION_HOURS))
    step_seconds = float(data.get("step_seconds", DEFAULT_STEP_SECONDS))
    if duration_hours <= 0 or step_seconds <= 0:
        raise ValueError("duration_hours and step_seconds must be positive")

    count = int(duration_hours * 3600.0 / step_seconds) + 1
    datetimes = [start + dt.timedelta(seconds=i * step_seconds) for i in range(count)]
    return ts.from_datetimes(datetimes)


def main():
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} <orbit.json>")
    try:
        ts = load.timescale()
        satellite, name, data = load_orbit(sys.argv[1], ts)
        t = sample_times(data, ts)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        sys.exit(f"error: {exc}")

    altitudes = satellite.at(t).subpoint().elevation.km

    print(f"Satellite: {name}")
    print(f"Samples:   {len(altitudes)}")
    print(f"Min altitude:    {altitudes.min():.3f} km")
    print(f"Max altitude:    {altitudes.max():.3f} km")
    print(f"Median altitude: {statistics.median(altitudes):.3f} km")


if __name__ == "__main__":
    main()