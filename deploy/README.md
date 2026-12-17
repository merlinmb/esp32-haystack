# Self-hosted Macless Haystack (fork)

This fork is intended to run as a self-hosted web stack on Linux (for example
a Raspberry Pi). It serves the redesigned Flutter web frontend and the Python
endpoint from Docker. The Android application is not part of this fork.

## Containers

- `endpoint` (`macless-haystack`): Python endpoint on port `6176`. Device keys
  and configuration live in the host folder `/home/pi/portainer_data/haystack`, mounted at
  `/app/endpoint/data`. Change the path in `docker-compose.yml` to use another
  folder.
- `web` (`macless-haystack-web`): nginx on port `8081`. Serves the Flutter web
  build and proxies `/endpoint` to the endpoint container, so the frontend can
  use the same origin by default.

## Build and start the web frontend

Build the Flutter web app first (Flutter 3.38.5 is used by CI):

```bash
cd macless_haystack
flutter pub get
flutter build web --release --base-href "/"
mkdir -p ../deploy/web/html
cp -R build/web/. ../deploy/web/html/
```

Then, from the repository root:

```bash
docker compose build
docker compose up -d --no-deps web
```

Open `http://<host>:8081`. The default endpoint URL is
`<frontend-origin>/endpoint`; it can be overridden in Settings.

## Endpoint registration and CoreADI

The endpoint needs the proprietary x86_64 `CoreADI` library and an interactive
Apple ID registration (Apple ID, password and 2FA). See
[FAQ.md](../FAQ.md#how-do-i-install-coreadi) for extracting `CoreADI.x86_64`
from iTunes 12.8.3.

Create the data folder, copy `CoreADI.x86_64` and the default `config.ini`
into it and configure the external API key before the first start. Unlike a
named Docker volume, a host folder is not pre-filled from the image. The `CoreADI` file from iTunes is a
universal Mach-O; extract the thin `x86_64` slice first (the emulator rejects
the fat binary with `fat Mach-O: use the thin slice`):

```bash
python3 deploy/extract_macho_x86_64.py \
  /path/to/extracted/CoreADI /tmp/CoreADI.x86_64
```

Copy it and the default `config.ini` from this repository into the data
folder, then set an external API key:

```bash
mkdir -p /home/pi/portainer_data/haystack
cp /tmp/CoreADI.x86_64 /home/pi/portainer_data/haystack/CoreADI.x86_64
chmod 600 /home/pi/portainer_data/haystack/CoreADI.x86_64
cp endpoint/data/config.ini /home/pi/portainer_data/haystack/config.ini
sed -i "s/^external_api_key=.*/external_api_key=YOUR_SECRET_KEY/" /home/pi/portainer_data/haystack/config.ini
```

The endpoint runs as root, so files it creates in the folder (such as
`auth_adi.json` and `devices.json`) are owned by root; use `sudo` to edit them.

Run the interactive first registration in a one-off container:

```bash
docker compose run --rm endpoint
```

Prompts appear in this order: second-factor method (press Enter for the
default `trusteddevice`; `sms` is optional), Apple ID, password (hidden), and
then the 2FA code. Approve the Apple prompt on one of your trusted devices and
enter the code promptly. On success `auth_adi.json` is written to `/home/pi/portainer_data/haystack` and
the endpoint starts serving. Press `Ctrl+C`, then start the stack normally:

```bash
docker compose up -d
```

If a registration attempt fails, attach to the service interactively again:

```bash
docker compose stop endpoint
docker compose run --rm endpoint
```

Useful checks:

```bash
docker logs -f macless-haystack
curl http://localhost:6176/health
curl http://localhost:8081/endpoint/health
```

## External latest-location API

The endpoint keeps a server-side device registry in
`/app/endpoint/data/devices.json` (`/home/pi/portainer_data/haystack/devices.json` on the host). The web frontend syncs its
devices there automatically when **Settings -> External API -> Sync devices for
external API** is enabled, or when **Sync devices now** is pressed. The private
keys are uploaded from the browser to the endpoint; the endpoint never returns
them in API responses.

Set `external_api_key` in `config.ini` and send it as `X-API-Key: <key>` or
`Authorization: Bearer <key>`. If endpoint Basic authentication is configured,
Basic credentials are also accepted. If `external_api_key` is blank, either
Basic authentication or, when that is also blank, an unauthenticated request is
accepted.

### Endpoints

- `GET /api/devices` lists registered devices without private keys.
- `PUT /api/devices` replaces the device registry. The body can be a JSON array
  or `{"devices": [...]}`. Each entry requires `name` and `privateKey` (base64,
  28-byte secp224r1 scalar); `id`, `additionalKeys` (list of base64 private
  keys) and `isActive` are optional. This matches the fields exported in
  `AccessoryDTO`/`generate_keys.py` device files.
- `GET /api/devices/<id-or-name>/location?days=7` fetches the newest
  decryptable Find My report for that device and returns decrypted coordinates.
  `days` must be between 1 and 7 (default 7). Query by numeric device `id` if
  device names are duplicated.

Example:

```bash
curl -H "X-API-Key: YOUR_SECRET_KEY" \
  http://localhost:6176/api/devices
curl -H "X-API-Key: YOUR_SECRET_KEY" \
  "http://localhost:6176/api/devices/1/location?days=1"
```

Success response:

```json
{
  "device": {"id": "1", "name": "Backpack"},
  "location": {
    "latitude": 52.520008,
    "longitude": 13.404954,
    "accuracy": 35,
    "confidence": 2,
    "status": 64,
    "batteryStatus": "ok",
    "timestamp": "2026-01-01T12:00:00Z",
    "timestampUnix": 1767268800,
    "hashedAdvertisementKey": "..."
  }
}
```

Errors are returned as JSON with an `error` code and `message`: `400`
invalid input, `401` unauthorized, `404` unknown device or no reports, `409`
ambiguous device name, `502`/`504` upstream Find My failures. Times are UTC.
