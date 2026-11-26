"""
Extract GPS coordinates, timestamp and camera details from image(s) using EXIF data.

Usage:
    python image_metadata.py photo.jpg
    python image_metadata.py photos_folder
    python image_metadata.py photos_folder --csv metadata.csv

Use in your own code:
    from image_metadata import get_image_metadata
    info = get_image_metadata("photo.jpg")
    print(info["latitude"], info["longitude"], info["timestamp"])
"""
import argparse
import csv
import os
from datetime import datetime
from pathlib import Path

from PIL import Image

EXIF_IFD = 0x8769
GPS_IFD = 0x8825
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".heic"}


def _to_degrees(dms):
    """Convert (degrees, minutes, seconds) to decimal degrees."""
    d, m, s = (float(x) for x in dms)
    return d + m / 60.0 + s / 3600.0


def get_image_metadata(path):
    """Return a dict with timestamp, GPS location and camera info (None if missing)."""
    path = str(path)
    info = {
        "file": os.path.basename(path),
        "width": None,
        "height": None,
        "timestamp": None,
        "timestamp_source": None,
        "latitude": None,
        "longitude": None,
        "altitude_m": None,
        "camera": None,
        "maps_link": None,
    }

    img = Image.open(path)
    info["width"], info["height"] = img.size
    exif = img.getexif()

    exif_ifd = {}
    gps = {}
    if exif:
        try:
            exif_ifd = exif.get_ifd(EXIF_IFD)
        except Exception:
            pass
        try:
            gps = exif.get_ifd(GPS_IFD)
        except Exception:
            pass

        # ---- Camera ----
        make = str(exif.get(0x010F, "")).strip()
        model = str(exif.get(0x0110, "")).strip()
        camera = f"{make} {model}".strip()
        info["camera"] = camera or None

        # ---- Timestamp (when the photo was taken) ----
        raw_time = exif_ifd.get(0x9003) or exif_ifd.get(0x9004) or exif.get(0x0132)
        if raw_time:
            try:
                taken = datetime.strptime(str(raw_time).strip(), "%Y:%m:%d %H:%M:%S")
                info["timestamp"] = taken.strftime("%Y-%m-%d %H:%M:%S")
                info["timestamp_source"] = "EXIF (time photo was taken)"
            except ValueError:
                pass

    # ---- GPS ----
    if gps and gps.get(2) and gps.get(4):
        try:
            lat = _to_degrees(gps[2])
            lon = _to_degrees(gps[4])
            if str(gps.get(1, "N")).upper().startswith("S"):
                lat = -lat
            if str(gps.get(3, "E")).upper().startswith("W"):
                lon = -lon
            info["latitude"] = round(lat, 6)
            info["longitude"] = round(lon, 6)
            info["maps_link"] = f"https://www.google.com/maps?q={lat:.6f},{lon:.6f}"
        except (TypeError, ValueError, ZeroDivisionError):
            pass

        if gps.get(6) is not None:
            try:
                alt = float(gps[6])
                ref = gps.get(5, 0)
                if ref in (1, b"\x01"):
                    alt = -alt
                info["altitude_m"] = round(alt, 1)
            except (TypeError, ValueError):
                pass

    # ---- Fallback timestamp: file modified time ----
    if info["timestamp"] is None:
        modified = datetime.fromtimestamp(os.path.getmtime(path))
        info["timestamp"] = modified.strftime("%Y-%m-%d %H:%M:%S")
        info["timestamp_source"] = "file modified time (no EXIF date found)"

    return info


def print_info(info):
    print("-" * 50)
    has_any_metadata = any(value is not None for key, value in info.items() if key not in {"file", "maps_link"})

    for key, value in info.items():
        print(f"{key:18}: {value if value is not None else 'Not available'}")

    if info["latitude"] is None and info["longitude"] is None:
        print("\nNo GPS metadata found in this image.")
        print("This may happen if the image was taken with location disabled, edited, compressed, or shared through apps that remove EXIF metadata.")

    if not has_any_metadata:
        print("\nNo EXIF metadata was found for this image.")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("path", help="image file or folder of images")
    p.add_argument("--csv", help="save results to this CSV file")
    args = p.parse_args()

    target = Path(args.path)
    if target.is_dir():
        files = sorted(f for f in target.iterdir() if f.suffix.lower() in IMAGE_EXT)
    else:
        files = [target]

    if not files:
        raise SystemExit("No images found.")

    results = []
    for f in files:
        try:
            info = get_image_metadata(f)
        except Exception as e:
            print(f"Could not read {f.name}: {e}")
            continue
        results.append(info)
        print_info(info)

    if args.csv and results:
        with open(args.csv, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(results[0].keys()))
            writer.writeheader()
            writer.writerows(results)
        print(f"\nSaved {len(results)} row(s) to {args.csv}")


if __name__ == "__main__":
    main()