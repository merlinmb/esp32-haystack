"""Decrypts the most recent Find My report for a registered device."""

import base64
import logging
from datetime import timezone

from findmy.reports.reports import LocationReport

from devices import device_key_pairs

logger = logging.getLogger(__name__)

POINT_CORRECTION = 0xFFFFFFFF / 10000000
BATTERY_LEVELS = {
    0: "ok",
    1: "medium",
    2: "low",
    3: "criticalLow",
}


def _correct_coordinate(value, threshold):
    if value > threshold:
        value -= POINT_CORRECTION
    if value < -threshold:
        value += POINT_CORRECTION
    return value


def _battery_status(status):
    if status > 0:
        return BATTERY_LEVELS.get((status >> 6) & 0x3)
    return None


def decrypt_latest_location(device, results):
    """Return the newest decryptable report as a location dictionary."""
    keys_by_hash = {
        key.hashed_adv_key_b64: key for key in device_key_pairs(device)
    }

    for entry in results:
        hashed_key_b64 = entry.get("id")
        key = keys_by_hash.get(hashed_key_b64)
        if key is None:
            continue
        try:
            payload = base64.b64decode(entry["payload"])
            report = LocationReport(payload, base64.b64decode(hashed_key_b64))
            report.decrypt(key)
            latitude = _correct_coordinate(report.latitude, 90)
            longitude = _correct_coordinate(report.longitude, 180)
            status = report.status
        except Exception as error:
            logger.warning(
                "Skipping report that could not be decrypted for device %s: %s",
                device.get("id"),
                error,
            )
            continue

        timestamp = report.timestamp
        utc_timestamp = timestamp.astimezone(timezone.utc)
        return {
            "device": {
                "id": device["id"],
                "name": device["name"],
            },
            "location": {
                "latitude": latitude,
                "longitude": longitude,
                "accuracy": report.horizontal_accuracy,
                "confidence": report.confidence,
                "status": status,
                "batteryStatus": _battery_status(status),
                "timestamp": utc_timestamp.isoformat().replace("+00:00", "Z"),
                "timestampUnix": int(utc_timestamp.timestamp()),
                "hashedAdvertisementKey": hashed_key_b64,
            },
        }

    return None
