"""Persistent device registry used by the external location API."""

import base64
import json
import logging
import os
from pathlib import Path

from findmy.keys import KeyPair

import mh_config

logger = logging.getLogger(__name__)


class DeviceStoreError(Exception):
    """Raised when the device registry cannot be read or written."""


class InvalidDeviceError(DeviceStoreError):
    """Raised when a device import payload is invalid."""


class DeviceNotFoundError(DeviceStoreError):
    """Raised when no device matches the requested identifier."""


class AmbiguousDeviceError(DeviceStoreError):
    """Raised when an identifier matches more than one device name."""


def get_devices_file():
    return Path(mh_config.getConfigPath()) / "devices.json"


def _key_pair(private_key):
    if not isinstance(private_key, str) or not private_key.strip():
        raise InvalidDeviceError("privateKey is required")
    try:
        raw = base64.b64decode(private_key.strip(), validate=True)
    except Exception as error:
        raise InvalidDeviceError("privateKey is not valid base64") from error
    if len(raw) != 28:
        raise InvalidDeviceError("privateKey must decode to 28 bytes")
    try:
        return KeyPair(raw)
    except Exception as error:
        raise InvalidDeviceError("privateKey is not a valid secp224r1 key") from error


def normalize_device(raw):
    if not isinstance(raw, dict):
        raise InvalidDeviceError("Each device must be a JSON object")

    name = str(raw.get("name") or "").strip()
    if not name:
        raise InvalidDeviceError("Device name is required")

    raw_id = raw.get("id")
    device_id = str(raw_id).strip() if raw_id is not None else ""
    if not device_id:
        device_id = name

    private_key = raw.get("privateKey")
    _key_pair(private_key)

    additional_keys = raw.get("additionalKeys") or []
    if not isinstance(additional_keys, list):
        raise InvalidDeviceError("additionalKeys must be a list")
    normalized_additional_keys = []
    for key in additional_keys:
        _key_pair(key)
        normalized_additional_keys.append(key.strip())

    return {
        "id": device_id,
        "name": name,
        "privateKey": private_key.strip(),
        "additionalKeys": normalized_additional_keys,
        "isActive": bool(raw.get("isActive", True)),
    }


def load_devices():
    path = get_devices_file()
    if not path.is_file():
        return []
    try:
        with path.open(encoding="utf-8") as stream:
            payload = json.load(stream)
    except (OSError, ValueError) as error:
        logger.error("Unable to read device registry %s: %s", path, error)
        raise DeviceStoreError("Unable to read device registry") from error
    if isinstance(payload, dict):
        payload = payload.get("devices")
    if not isinstance(payload, list):
        raise DeviceStoreError("Device registry has an invalid format")
    return payload


def _save_devices(devices):
    path = get_devices_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(devices, stream, indent=2)
    try:
        os.chmod(temporary, 0o600)
    except OSError:
        pass
    os.replace(temporary, path)


def replace_devices(payload):
    if isinstance(payload, dict):
        payload = payload.get("devices")
    if not isinstance(payload, list):
        raise InvalidDeviceError("Expected a JSON array of devices or {\"devices\": [...]}")

    normalized = []
    seen_ids = set()
    for raw in payload:
        device = normalize_device(raw)
        if device["id"] in seen_ids:
            raise InvalidDeviceError(f"Duplicate device id: {device['id']}")
        seen_ids.add(device["id"])
        normalized.append(device)

    _save_devices(normalized)
    logger.info("Stored %d device(s) in the external API registry", len(normalized))
    return normalized


def public_device(device):
    keys = device_key_pairs(device)
    return {
        "id": device["id"],
        "name": device["name"],
        "isActive": bool(device.get("isActive", True)),
        "hashedAdvertisementKeys": [key.hashed_adv_key_b64 for key in keys],
    }


def device_key_pairs(device):
    pairs = [_key_pair(device.get("privateKey"))]
    for key in device.get("additionalKeys") or []:
        pairs.append(_key_pair(key))
    return pairs


def find_device(identifier):
    identifier = str(identifier).strip()
    if not identifier:
        raise DeviceNotFoundError("Device identifier is required")

    devices = load_devices()
    for device in devices:
        if str(device.get("id")) == identifier:
            return device

    matches = [
        device
        for device in devices
        if str(device.get("name", "")).casefold() == identifier.casefold()
    ]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise AmbiguousDeviceError(
            f"Multiple devices are named '{identifier}'; query by numeric device id instead"
        )
    raise DeviceNotFoundError(f"Device '{identifier}' was not found")
