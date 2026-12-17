#!/usr/bin/env python3

import base64
import hmac
import json
import logging
import os
import ssl
import subprocess
import sys
import time
from collections import OrderedDict
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import requests

import mh_config
from devices import (
    AmbiguousDeviceError,
    DeviceNotFoundError,
    DeviceStoreError,
    InvalidDeviceError,
    device_key_pairs,
    find_device,
    load_devices,
    public_device,
    replace_devices,
)
from location_lookup import decrypt_latest_location
from register import apple_cryptography, legacy_anisette, macos_findmy

logger = logging.getLogger()


def get_git_info():
    repository = Path(__file__).resolve().parents[1]
    try:
        commit = subprocess.run(
            ["git", "-C", str(repository), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            check=True,
            text=True,
            timeout=2,
        ).stdout.strip()
        branch = subprocess.run(
            ["git", "-C", str(repository), "branch", "--show-current"],
            capture_output=True,
            check=True,
            text=True,
            timeout=2,
        ).stdout.strip() or "HEAD"
        return commit or "unknown", branch
    except (
        OSError,
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
    ) as error:
        logger.warning("Unable to read Git metadata: %s", error)
        return "unknown", "unknown"


def get_authentication_backend():
    adi_auth = os.path.exists(mh_config.getConfigFile())
    legacy_auth = os.path.exists(mh_config.getLegacyConfigFile())
    if adi_auth:
        return "CoreADI (auth_adi.json)"
    if legacy_auth:
        return "Legacy Anisette (auth.json)"
    return "CoreADI registration pending"


def get_status_response():
    authentication_backend = get_authentication_backend()
    git_commit, git_branch = get_git_info()
    adi_mode = authentication_backend.startswith("CoreADI")
    coreadi_path = Path(mh_config.getConfigPath()) / "CoreADI.x86_64"
    coreadi_status = "present" if coreadi_path.is_file() else "missing"
    endpoint_auth = (
        mh_config.getEndpointUser() not in (None, "")
        or mh_config.getEndpointPass() not in (None, "")
    )
    tls = os.path.isfile(mh_config.getCertFile())
    binding_address = mh_config.getBindingAddress() or "0.0.0.0 (all interfaces)"

    lines = [
        "Macless-Haystack endpoint is running.",
        "",
        f"Git commit: {git_commit}",
        f"Git branch: {git_branch}",
        f"Authentication backend: {authentication_backend}",
        f"CoreADI library: {coreadi_status if adi_mode else 'not required (legacy mode)'}",
        "",
        "Settings:",
        f"Binding address: {binding_address}",
        f"Port: {mh_config.getPort()}",
        f"TLS: {'enabled' if tls else 'disabled'}",
        f"Endpoint authentication: {'enabled' if endpoint_auth else 'disabled'}",
        "",
        "API:",
        "GET /  status information",
        "POST / Find My reports",
        "GET /api/devices  list external API devices",
        "PUT /api/devices  replace external API devices",
        "GET /api/devices/{id-or-name}/location  latest decrypted location",
        "",
        "No credentials or authentication tokens are displayed.",
        "",
    ]
    return "\n".join(lines)


class ServerHandler(BaseHTTPRequestHandler):
    request_timeout = 120

    def setup(self):
        super().setup()
        self.connection.settimeout(self.request_timeout)

    def addCORSHeaders(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header(
            'Access-Control-Allow-Headers',
            'Content-Type, Authorization, X-API-Key, X-Requested-With',
        )
        self.send_header('Access-Control-Allow-Private-Network', 'true')

    def _endpoint_basic_configured(self):
        endpoint_user = mh_config.getEndpointUser()
        endpoint_pass = mh_config.getEndpointPass()
        return not (
            (endpoint_user is None or endpoint_user == "")
            and (endpoint_pass is None or endpoint_pass == "")
        )

    def authenticate(self):
        if not self._endpoint_basic_configured():
            return True

        endpoint_user = mh_config.getEndpointUser()
        endpoint_pass = mh_config.getEndpointPass()
        auth_header = self.headers.get('authorization')
        if auth_header:
            try:
                auth_type, auth_encoded = auth_header.split(None, 1)
                if auth_type.lower() == 'basic':
                    auth_decoded = base64.b64decode(auth_encoded).decode('utf-8')
                    username, password = auth_decoded.split(':', 1)
                    if username == endpoint_user and password == endpoint_pass:
                        return True
            except (ValueError, UnicodeDecodeError):
                return False

        return False

    def authenticateApi(self):
        api_key = (mh_config.getExternalApiKey() or "").strip()
        if api_key:
            provided = (self.headers.get('x-api-key') or "").strip()
            auth_header = self.headers.get('authorization') or ""
            if not provided and auth_header.lower().startswith("bearer "):
                provided = auth_header[7:].strip()
            if provided and hmac.compare_digest(
                provided.encode("utf-8"), api_key.encode("utf-8")
            ):
                return True

        if self._endpoint_basic_configured():
            return self.authenticate()

        return not api_key

    def _send_json(self, status_code, payload, extra_headers=None, cors=True):
        body = json.dumps(payload).encode('utf-8')
        self.send_response(status_code)
        if cors:
            self.addCORSHeaders()
        self.send_header('Content-type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _send_api_auth_error(self):
        self._send_json(
            401,
            {"error": "unauthorized", "message": "Invalid or missing API credentials"},
            extra_headers={'WWW-Authenticate': 'Basic realm="Auth Realm"'},
        )

    def _read_json_body(self):
        content_length = int(self.headers.get('content-length') or 0)
        if content_length <= 0:
            raise ValueError("Request body is empty")
        raw_body = self.rfile.read(content_length)
        try:
            return json.loads(raw_body)
        except ValueError as error:
            raise ValueError("Request body is not valid JSON") from error

    def do_OPTIONS(self):
        self.send_response(200, "ok")
        self.addCORSHeaders()
        self.end_headers()

    def do_GET(self):
        parsed = urlsplit(self.path)
        path = parsed.path

        if path == "/health":
            response = b"ok\n"
            self.send_response(200)
            self.send_header('Content-type', 'text/plain; charset=utf-8')
            self.send_header('Content-Length', str(len(response)))
            self.end_headers()
            self.wfile.write(response)
            return

        if path == "/api" or path.startswith("/api/"):
            self.handle_api_get(parsed)
            return

        if not self.authenticate():
            self.send_response(401)
            self.addCORSHeaders()
            self.send_header('WWW-Authenticate', 'Basic realm="Auth Realm"')
            self.end_headers()
            return
        self.send_response(200)
        self.addCORSHeaders()
        response = get_status_response()
        self.send_header('Content-type', 'text/plain; charset=utf-8')
        self.send_header('Content-Length', str(len(response.encode('utf-8'))))
        self.end_headers()
        self.wfile.write(response.encode('utf-8'))

    def handle_api_get(self, parsed):
        if not self.authenticateApi():
            self._send_api_auth_error()
            return

        path = parsed.path.rstrip("/")
        if path == "/api/devices":
            try:
                devices = [public_device(device) for device in load_devices()]
            except DeviceStoreError as error:
                self._send_json(500, {"error": "device_store_error", "message": str(error)})
                return
            self._send_json(200, {"devices": devices})
            return

        if path == "/api/devices/export":
            self.handle_api_export()
            return

        prefix = "/api/devices/"
        suffix = "/location"
        if path.startswith(prefix) and path.endswith(suffix):
            encoded_identifier = path[len(prefix):-len(suffix)]
            identifier = unquote(encoded_identifier).strip("/")
            if not identifier or "/" in identifier:
                self._send_json(404, {"error": "not_found", "message": "Unknown API endpoint"})
                return
            query = parse_qs(parsed.query)
            raw_days = query.get("days", ["7"])[0]
            try:
                days = int(raw_days)
            except ValueError:
                days = 0
            if days < 1 or days > 7:
                self._send_json(
                    400,
                    {"error": "invalid_days", "message": "days must be an integer between 1 and 7"},
                )
                return
            self.handle_api_location(identifier, days)
            return

        self._send_json(404, {"error": "not_found", "message": "Unknown API endpoint"})

    def handle_api_export(self):
        """Return the full registry, private keys included, so another
        browser can load the same devices. Refused when the endpoint has no
        credentials configured, as the keys would otherwise be public."""
        api_key = (mh_config.getExternalApiKey() or "").strip()
        if not api_key and not self._endpoint_basic_configured():
            self._send_json(
                403,
                {
                    "error": "auth_not_configured",
                    "message": "Set external_api_key or endpoint_user/endpoint_pass to export devices",
                },
            )
            return
        try:
            devices = load_devices()
        except DeviceStoreError as error:
            self._send_json(500, {"error": "device_store_error", "message": str(error)})
            return
        self._send_json(200, {"devices": devices}, extra_headers={"Cache-Control": "no-store"})

    def handle_api_location(self, identifier, days):
        try:
            device = find_device(identifier)
        except AmbiguousDeviceError as error:
            self._send_json(409, {"error": "ambiguous_device", "message": str(error)})
            return
        except DeviceNotFoundError as error:
            self._send_json(404, {"error": "device_not_found", "message": str(error)})
            return
        except DeviceStoreError as error:
            self._send_json(500, {"error": "device_store_error", "message": str(error)})
            return

        hashed_ids = [key.hashed_adv_key_b64 for key in device_key_pairs(device)]
        try:
            result = fetch_reports(hashed_ids, days)
        except requests.exceptions.Timeout:
            logger.error("Timeout while contacting Apple's Find My service")
            self._send_json(504, {"error": "upstream_timeout", "message": "Apple Find My request timed out"})
            return
        except Exception as error:
            logger.error("Unable to fetch reports for device %s: %s", device["id"], error, exc_info=True)
            self._send_json(502, {"error": "upstream_error", "message": "Unable to fetch location reports"})
            return

        location = decrypt_latest_location(device, result.get("results", []))
        if location is None:
            self._send_json(
                404,
                {
                    "error": "no_location_reports",
                    "message": "No location reports were found for this device in the selected time range",
                },
            )
            return
        self._send_json(200, location)

    def do_PUT(self):
        path = urlsplit(self.path).path.rstrip("/")
        if path != "/api/devices":
            self._send_json(404, {"error": "not_found", "message": "Unknown API endpoint"})
            return
        if not self.authenticateApi():
            self._send_api_auth_error()
            return
        try:
            payload = self._read_json_body()
            devices = replace_devices(payload)
        except (ValueError, InvalidDeviceError) as error:
            self._send_json(400, {"error": "invalid_request", "message": str(error)})
            return
        except DeviceStoreError as error:
            self._send_json(500, {"error": "device_store_error", "message": str(error)})
            return
        self._send_json(
            200,
            {"count": len(devices), "devices": [public_device(device) for device in devices]},
        )

    def do_POST(self):
        path = urlsplit(self.path).path
        if path == "/api" or path.startswith("/api/"):
            if not self.authenticateApi():
                self._send_api_auth_error()
                return
            self._send_json(404, {"error": "not_found", "message": "Unknown API endpoint"})
            return
        if not self.authenticate():
            self.send_response(401)
            self.addCORSHeaders()
            self.send_header('WWW-Authenticate', 'Basic realm="Auth Realm"')
            self.end_headers()
            return
        try:
            body = self._read_json_body()
            ids = list(body['ids'])
            days = body.get('days', 7)
        except (ValueError, KeyError, TypeError) as error:
            self._send_json(400, {"error": "invalid_request", "message": str(error)})
            return

        logger.debug('Getting with post: ids=%s days=%s', len(ids), days)
        try:
            result = fetch_reports(ids, days)
            self.send_response(200)
            # send response headers
            self.addCORSHeaders()
            self.end_headers()

            # send the body of the response
            responseBody = json.dumps(result)
            self.wfile.write(responseBody.encode())
        except requests.exceptions.Timeout:
            logger.error("Timeout while contacting Apple's Find My service")
            self.send_response(504)
            self.addCORSHeaders()
            self.end_headers()
        except Exception as e:
            logger.error(f"Unknown error occurred {e}", exc_info=True)
            self.send_response(501)
            self.addCORSHeaders()
            self.end_headers()

    def getCurrentTimes(self):
        clientTime = datetime.now(timezone.utc).replace(microsecond=0).isoformat() + 'Z'
        clientTimestamp = int(datetime.now().strftime('%s'))
        return clientTime, time.tzname[1], clientTimestamp


def getAuth(regenerate=False):
    if os.path.exists(mh_config.getConfigFile()) or not os.path.exists(
        mh_config.getLegacyConfigFile()
    ):
        return apple_cryptography.getAuth(regenerate=regenerate)

    with open(mh_config.getLegacyConfigFile(), "r") as stream:
        value = json.load(stream)
    return value["dsid"], value["searchPartyToken"]


def generate_headers():
    if os.path.exists(mh_config.getConfigFile()) or not os.path.exists(
        mh_config.getLegacyConfigFile()
    ):
        return macos_findmy.generate_headers()
    return legacy_anisette.generate_headers()


def fetch_reports(ids, days):
    logger.debug('Querying for ' + str(days) + ' days')
    unixEpoch = int(datetime.now().strftime('%s'))
    startdate = unixEpoch - (60 * 60 * 24 * days)

    # Date is always 1, because it has no effect
    data = {"search": [
        {"startDate": 1, "ids": list(ids)}]}

    with requests.post(
        "https://gateway.icloud.com/acsnservice/fetch",
        auth=getAuth(regenerate=False),
        headers=generate_headers(),
        json=data,
        timeout=(10, 60),
    ) as r:
        r.raise_for_status()

    logger.debug('Return from fetch service:')
    logger.debug(r.content.decode())
    result = json.loads(r.content.decode())
    results = result['results']

    newResults = OrderedDict()

    for idx, entry in enumerate(results):
        payload = base64.b64decode(entry['payload'])
        timestamp = int.from_bytes(payload[0:4], 'big') + 978307200
        if (timestamp > startdate):
            newResults[timestamp] = entry

    sorted_map = OrderedDict(sorted(newResults.items(), reverse=True))
    result["results"] = list(sorted_map.values())
    return result



if __name__ == "__main__":
    adi_auth = os.path.exists(mh_config.getConfigFile())
    legacy_auth = os.path.exists(mh_config.getLegacyConfigFile())
    if adi_auth:
        logging.info("Using macOS CoreADI authentication")
    elif legacy_auth:
        logging.info("Using legacy auth.json with legacy Anisette headers")
    else:
        logging.info("No auth-token found; registering with macOS CoreADI")
        apple_cryptography.registerDevice()

    Handler = ServerHandler

    httpd = ThreadingHTTPServer(
        (mh_config.getBindingAddress(), mh_config.getPort()),
        Handler,
    )
    httpd.timeout = 30
    address = mh_config.getBindingAddress() + ":" + str(mh_config.getPort())
    if os.path.isfile(mh_config.getCertFile()):
        logger.info("Certificate file " + mh_config.getCertFile() +
                    " exists, so using SSL")
        ssl_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ssl_context.load_cert_chain(certfile=mh_config.getCertFile(
        ), keyfile=mh_config.getKeyFile() if os.path.isfile(mh_config.getKeyFile()) else None)

        httpd.socket = ssl_context.wrap_socket(httpd.socket, server_side=True)

        logger.info("serving at " + address + " over HTTPS")
    else:
        logger.info("Certificate file " + mh_config.getCertFile() +
                    " not found, so not using SSL")
        logger.info("serving at " + address + " over HTTP")
    user = mh_config.getEndpointUser()
    passw = mh_config.getEndpointPass()
    if (user is None or user == "") and (passw is None or passw == ""):
        logger.warning("Endpoint is not protected by authentication")
    else:
        logger.info("Endpoint is protected by authentication")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        logger.info('Server stopped')
