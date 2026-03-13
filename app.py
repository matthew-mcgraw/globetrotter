import os
import json
from glob import glob
import xml.etree.ElementTree as ET

from flask import Flask, render_template, send_from_directory, make_response

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TRACK_DIR = os.path.join(BASE_DIR, "data", "tracks")
STATIC_DIR = os.path.join(BASE_DIR, "static")

app = Flask(__name__, static_folder="static", template_folder="templates")

# TCX namespace (from your file)
TCX_NS = {"tcx": "http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2"}


def parse_tcx_file(path):
    """
    Parse a TCX file and return a list of polylines.
    Each polyline is a list of [lon, lat] points (GeoJSON LineString).
    We make one polyline per Lap's Track.
    """
    tree = ET.parse(path)
    root = tree.getroot()

    polylines = []

    activities = root.find("tcx:Activities", TCX_NS)
    if activities is None:
        return polylines

    for activity in activities.findall("tcx:Activity", TCX_NS):
        for lap in activity.findall("tcx:Lap", TCX_NS):
            track = lap.find("tcx:Track", TCX_NS)
            if track is None:
                continue

            coords = []
            for tp in track.findall("tcx:Trackpoint", TCX_NS):
                pos = tp.find("tcx:Position", TCX_NS)
                if pos is None:
                    continue

                lat_el = pos.find("tcx:LatitudeDegrees", TCX_NS)
                lon_el = pos.find("tcx:LongitudeDegrees", TCX_NS)
                if lat_el is None or lon_el is None:
                    continue

                try:
                    lat = float(lat_el.text)
                    lon = float(lon_el.text)
                except (TypeError, ValueError):
                    continue

                coords.append([lon, lat])  # GeoJSON uses [lon, lat]

            if len(coords) >= 2:
                polylines.append(coords)

    return polylines


def build_geojson():
    """
    Scan data/tracks for .tcx files, parse them, and write static/tracks.geojson
    """
    features = []
    os.makedirs(STATIC_DIR, exist_ok=True)

    for path in glob(os.path.join(TRACK_DIR, "*.tcx")):
        polylines = parse_tcx_file(path)
        source_name = os.path.basename(path)

        for coords in polylines:
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "LineString", "coordinates": coords},
                    "properties": {"source_file": source_name},
                }
            )

    geojson = {"type": "FeatureCollection", "features": features}

    out_path = os.path.join(STATIC_DIR, "tracks.geojson")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(geojson, f)

    print(f"Saved {len(features)} line features to {out_path}")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/tracks.geojson")
def tracks_geojson():
    # Optional: disable caching so you always see updates during dev
    resp = make_response(
        send_from_directory(STATIC_DIR, "tracks.geojson", mimetype="application/json")
    )
    resp.headers["Cache-Control"] = "no-store"
    return resp


if __name__ == "__main__":
    build_geojson()  # rebuild anytime you add new .tcx files
    app.run(debug=True)  # open http://127.0.0.1:5000
