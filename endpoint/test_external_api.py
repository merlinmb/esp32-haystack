"""Tests for the server-side device registry and external location API."""

import base64
import hashlib
import json
import os
import secrets
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import mh_config
from devices import (
    InvalidDeviceError,
    find_device,
    load_devices,
    replace_devices,
)
from location_lookup import decrypt_latest_location


def make_device():
    private_bytes = secrets.token_bytes(28)
    key = ec.derive_private_key(
        int.from_bytes(private_bytes, "big"), ec.SECP224R1()
    )
    public_bytes = key.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.CompressedPoint,
    )
    hashed = base64.b64encode(hashlib.sha256(public_bytes[1:]).digest()).decode()
    return private_bytes, key, hashed


def make_report(private_key, hashed_key_b64, timestamp, latitude, longitude,
                accuracy=25, status=1 << 6, confidence=2):
    # Payload layout: timestamp, confidence, ephemeral public key, ciphertext, tag.
    ephemeral_key = ec.generate_private_key(ec.SECP224R1())
    ephemeral_public = ephemeral_key.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )
    shared = ephemeral_key.exchange(ec.ECDH(), private_key.public_key())
    symmetric = hashlib.sha256(
        shared + b"\x00\x00\x00\x01" + ephemeral_public
    ).digest()
    plaintext = (
        int(round(latitude * 10000000)).to_bytes(4, "big", signed=True)
        + int(round(longitude * 10000000)).to_bytes(4, "big", signed=True)
        + bytes([accuracy, status])
    )
    encrypted = AESGCM(symmetric[:16]).encrypt(symmetric[16:], plaintext, None)
    apple_epoch = 978307200
    payload = (
        int(timestamp.timestamp() - apple_epoch).to_bytes(4, "big")
        + bytes([confidence])
        + ephemeral_public
        + encrypted
    )
    return {
        "id": hashed_key_b64,
        "payload": base64.b64encode(payload).decode(),
    }


class DeviceRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_config_path = mh_config.CONFIG_PATH
        mh_config.CONFIG_PATH = self.temp_dir.name

    def tearDown(self):
        mh_config.CONFIG_PATH = self.original_config_path
        self.temp_dir.cleanup()

    def test_replace_find_and_validate_devices(self):
        private_bytes, _, hashed = make_device()
        payload = [{
            "id": 7,
            "name": "Backpack",
            "privateKey": base64.b64encode(private_bytes).decode(),
            "isActive": True,
        }]

        stored = replace_devices(payload)
        self.assertEqual(1, len(stored))
        self.assertEqual("7", stored[0]["id"])
        self.assertEqual("Backpack", find_device("7")["name"])
        self.assertEqual("Backpack", find_device("backpack")["name"])
        self.assertEqual([hashed], [
            key.hashed_adv_key_b64
            for key in __import__("devices").device_key_pairs(stored[0])
        ])

        with self.assertRaises(InvalidDeviceError):
            replace_devices([{**payload[0], "privateKey": "not-base64"}])
        self.assertEqual(1, len(load_devices()))

    def test_decrypts_latest_location_payload(self):
        private_bytes, key, hashed = make_device()
        device = replace_devices([{
            "id": "1",
            "name": "Keys",
            "privateKey": base64.b64encode(private_bytes).decode(),
        }])[0]
        timestamp = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
        result = decrypt_latest_location(
            device,
            [make_report(key, hashed, timestamp, 52.520008, 13.404954)],
        )

        self.assertIsNotNone(result)
        location = result["location"]
        self.assertAlmostEqual(52.520008, location["latitude"], places=6)
        self.assertAlmostEqual(13.404954, location["longitude"], places=6)
        self.assertEqual(25, location["accuracy"])
        self.assertEqual(2, location["confidence"])
        self.assertEqual("medium", location["batteryStatus"])
        self.assertEqual("2026-01-02T03:04:05Z", location["timestamp"])
        self.assertEqual(int(timestamp.timestamp()), location["timestampUnix"])
        self.assertNotIn("privateKey", result["device"])


class ExternalApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import mh_endpoint
        from http.server import ThreadingHTTPServer

        cls.mh_endpoint = mh_endpoint
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.original_config_path = mh_config.CONFIG_PATH
        mh_config.CONFIG_PATH = cls.temp_dir.name

        mh_config.config.set("Settings", "external_api_key", "test-secret")
        mh_config.config.set("Settings", "endpoint_user", "")
        mh_config.config.set("Settings", "endpoint_pass", "")

        cls.private_bytes, key, hashed = make_device()
        cls.timestamp = datetime(2026, 2, 3, 4, 5, 6, tzinfo=timezone.utc)
        cls.report = make_report(key, hashed, cls.timestamp, 48.137154, 11.576124)
        replace_devices([{
            "id": "1",
            "name": "Bag",
            "privateKey": base64.b64encode(cls.private_bytes).decode(),
        }])

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), mh_endpoint.ServerHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        mh_config.CONFIG_PATH = cls.original_config_path
        cls.temp_dir.cleanup()

    def request(self, method, path, body=None, api_key=None):
        headers = {}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if api_key is not None:
            headers["X-API-Key"] = api_key
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read().decode("utf-8"))

    def test_devices_require_api_key(self):
        status, payload = self.request("GET", "/api/devices")
        self.assertEqual(401, status)
        self.assertEqual("unauthorized", payload["error"])

        status, payload = self.request("GET", "/api/devices", api_key="test-secret")
        self.assertEqual(200, status)
        self.assertEqual("Bag", payload["devices"][0]["name"])
        self.assertNotIn("privateKey", payload["devices"][0])

    def test_export_returns_private_keys_only_with_auth(self):
        status, _ = self.request("GET", "/api/devices/export")
        self.assertEqual(401, status)

        status, payload = self.request("GET", "/api/devices/export", api_key="test-secret")
        self.assertEqual(200, status)
        self.assertEqual("Bag", payload["devices"][0]["name"])
        self.assertEqual(
            base64.b64encode(self.private_bytes).decode(),
            payload["devices"][0]["privateKey"],
        )

        mh_config.config.set("Settings", "external_api_key", "")
        try:
            status, payload = self.request("GET", "/api/devices/export")
            self.assertEqual(403, status)
            self.assertEqual("auth_not_configured", payload["error"])
        finally:
            mh_config.config.set("Settings", "external_api_key", "test-secret")

    def test_latest_location_endpoint_uses_fetched_reports(self):
        with mock.patch.object(
            self.mh_endpoint, "fetch_reports", return_value={"results": [self.report]}
        ) as fetch:
            status, payload = self.request(
                "GET",
                "/api/devices/1/location?days=1",
                api_key="test-secret",
            )
            self.assertEqual(200, status)
            self.assertAlmostEqual(48.137154, payload["location"]["latitude"], places=6)
            self.assertAlmostEqual(11.576124, payload["location"]["longitude"], places=6)
            self.assertEqual("2026-02-03T04:05:06Z", payload["location"]["timestamp"])
            fetch.assert_called_once()
            self.assertEqual(1, fetch.call_args.args[1])

        with mock.patch.object(
            self.mh_endpoint, "fetch_reports", return_value={"results": [self.report]}
        ):
            status, payload = self.request(
                "GET",
                "/api/devices/bag/location",
                api_key="test-secret",
            )
            self.assertEqual(200, status)
            self.assertEqual("1", payload["device"]["id"])

    def test_invalid_location_queries(self):
        status, payload = self.request(
            "GET", "/api/devices/1/location?days=0", api_key="test-secret"
        )
        self.assertEqual(400, status)
        self.assertEqual("invalid_days", payload["error"])

        status, payload = self.request(
            "GET", "/api/devices/missing/location", api_key="test-secret"
        )
        self.assertEqual(404, status)
        self.assertEqual("device_not_found", payload["error"])

        status, payload = self.request(
            "GET", "/api/devices/1/location?days=1", api_key="wrong"
        )
        self.assertEqual(401, status)

    def test_put_devices_replaces_registry(self):
        private_bytes, _, _ = make_device()
        payload = [{
            "id": "2",
            "name": "Replacement",
            "privateKey": base64.b64encode(private_bytes).decode(),
        }]
        try:
            status, result = self.request(
                "PUT", "/api/devices", body=payload, api_key="test-secret"
            )
            self.assertEqual(200, status)
            self.assertEqual(1, result["count"])
            self.assertEqual("2", result["devices"][0]["id"])

            status, result = self.request(
                "PUT", "/api/devices", body=[{"name": "Bad"}], api_key="test-secret"
            )
            self.assertEqual(400, status)
            self.assertEqual("invalid_request", result["error"])
        finally:
            replace_devices([{
                "id": "1",
                "name": "Bag",
                "privateKey": base64.b64encode(self.private_bytes).decode(),
            }])


if __name__ == "__main__":
    unittest.main()
