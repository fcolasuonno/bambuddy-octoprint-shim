# Bambuddy OctoPrint Shim

Lightweight Python FastAPI shim that bridges **Prusa EasyPrint's OctoPrint interface** (`POST /api/files/local`) to **Bambuddy's `/api/v1/` endpoints** (Library and Print Queue).

## Architecture & Request Flow

1. **Prusa EasyPrint** connects to `http://<your-server-ip>:5005` using the **OctoPrint** interface and an API key (`SHIM_API_KEY`).
2. EasyPrint calls `GET /api/version`, `GET /api/printer`, and `GET /api/files` for handshake/status checks, then uploads the sliced `.gcode` / `.3mf` via `POST /api/files/local` (with `print=true` if "Print right away" is selected).
3. The **Shim** authenticates against Bambuddy with `X-API-Key`, uploads the file to Bambuddy's Library (`POST /api/v1/library/files`), and—if `print=true` or `AUTO_QUEUE=true`—enqueues it to the configured printer (`POST /api/v1/queue/`).

## 1. Bambuddy Prerequisite Setup

1. Open Bambuddy → **Settings → API Keys → Create API Key**.
2. Name it `EasyPrint-Bridge` and grant permissions: **Read Status**, **Manage Library**, **Manage Queue**, and **Control Printer**.
3. Copy the generated `bb_...` key and note your printer's `printer_id` (check `GET http://<bambuddy-ip>:8000/api/v1/printers`).

## 2. Docker Compose

Use the included [`docker-compose.yml`](docker-compose.yml) (or copy it into your stack):

```yaml
services:
  easyprint-bambuddy-shim:
    image: ghcr.io/fcolasuonno/bambuddy-octoprint-shim:latest
    # Or build locally:
    # build: .
    container_name: easyprint-bambuddy-shim
    restart: unless-stopped
    ports:
      - "5005:5005"
    environment:
      # Use http://127.0.0.1:8000 if Bambuddy uses network_mode: host,
      # or http://bambuddy:8000 if both share a custom Docker bridge network
      - BAMBUDDY_URL=http://192.168.1.XXX:8000
      - BAMBUDDY_API_KEY=bb_your_generated_api_key_here
      - SHIM_API_KEY=easyprint-secret-token
      - TARGET_PRINTER_ID=1
      - AUTO_QUEUE=true
```

Start the container:

```bash
docker compose up -d
```

### Environment Variables

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `SHIM_API_KEY` | Yes | — | API key expected in the `X-API-Key` header from EasyPrint. Startup fails if unset or empty. |
| `BAMBUDDY_URL` | No | `http://127.0.0.1:8000` | Base URL of your Bambuddy instance. |
| `BAMBUDDY_API_KEY` | Yes* | `""` | Bambuddy API key (`bb_...`) sent as `X-API-Key` when uploading/queuing. (*Required for Bambuddy requests to succeed.) |
| `TARGET_PRINTER_ID` | No | `1` | Numeric Bambuddy printer ID to enqueue jobs to. |
| `AUTO_QUEUE` | No | `true` | If `true`, automatically enqueue uploaded files even when EasyPrint sends `print=false`. |

## 3. Prusa EasyPrint Settings

- **Enable direct access to printer over LAN:** Checked
- **Interface:** `OctoPrint`
- **Host / IP:** `http://<your-docker-host-ip>:5005`
- **API Key:** Must match `SHIM_API_KEY`

### Browser Security Notes (CORS & Local Network Access)

- **CORS:** Enabled in [`main.py`](main.py) via `CORSMiddleware` so browser preflight (`OPTIONS`) requests from `printables.com` / `easyprint.prusa3d.com` succeed.
- **Private Network Access (PNA):** The shim responds with `Access-Control-Allow-Private-Network: true` when requested by the browser. Chrome/Brave will prompt to allow `printables.com` to connect to devices on your local network—click **Allow**.
- **HTTPS Reverse Proxy:** If your browser blocks mixed-content `https://` → `http://` requests, place the shim behind a reverse proxy (e.g., Caddy) on an internal HTTPS subdomain.

## 4. Supported OctoPrint Endpoints

All endpoints require the `X-API-Key` header matching `SHIM_API_KEY` (returns `403` otherwise):

- `GET /api/version` — Returns OctoPrint API/server version metadata (`1.10.3`).
- `GET /api/printer` — Returns an `Operational` / `ready` printer state.
- `GET /api/files` — Returns an empty file list stub with reported free space.
- `POST /api/files/local` — Accepts multipart `file` upload (plus `print` and `select` form fields), uploads to Bambuddy's Library, and optionally enqueues the job.

## 5. Local Development (Without Docker)

Requires Python 3.12+:

```bash
pip install -r requirements.txt
export SHIM_API_KEY="easyprint-secret-token"
export BAMBUDDY_URL="http://127.0.0.1:8000"
export BAMBUDDY_API_KEY="bb_your_generated_api_key_here"
uvicorn main:app --host 0.0.0.0 --port 5005
```

## 6. CI/CD & Security

- **Docker Image Publishing:** [`.github/workflows/docker-publish.yml`](.github/workflows/docker-publish.yml) automatically builds and publishes multi-architecture images (`linux/amd64`, `linux/arm64`) to GitHub Container Registry (`ghcr.io/fcolasuonno/bambuddy-octoprint-shim`) on pushes to `main` and version tags (`v*.*.*`).
- **Security Scanning:** [`.github/workflows/security.yml`](.github/workflows/security.yml) runs `pip-audit` against `requirements.txt` and scans the built Docker image with Trivy (`HIGH` and `CRITICAL` vulnerabilities) on pushes, pull requests, and weekly schedules.
