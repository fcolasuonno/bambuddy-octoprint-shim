# Bambuddy OctoPrint Shim

Lightweight Python FastAPI shim that bridges **Prusa EasyPrint's OctoPrint interface** (`POST /api/files/local`) to **Bambuddy's `/api/v1/` endpoints** (Library and Print Queue).

## Architecture & Request Flow

1. **Prusa EasyPrint** connects to `http://<your-server-ip>:5005` using the **OctoPrint** interface and an API key (`SHIM_API_KEY`).
2. EasyPrint calls `GET /api/version` and `GET /api/printer` for handshake/status checks, then uploads the sliced `.gcode` / `.3mf` via `POST /api/files/local` (with `print=true` if "Print right away" is selected).
3. The **Shim** authenticates against Bambuddy with `X-API-Key`, uploads the file to Bambuddy's Library (`POST /api/v1/library/files`), and—if `print=true` or `AUTO_QUEUE=true`—enqueues it to the configured printer (`POST /api/v1/queue/`).

## 1. Bambuddy Prerequisite Setup

1. Open Bambuddy → **Settings → API Keys → Create API Key**.
2. Name it `EasyPrint-Bridge` and grant permissions: **Read Status**, **Manage Library**, **Manage Queue**, and **Control Printer**.
3. Copy the generated `bb_...` key and note your printer's `printer_id` (check `GET http://<bambuddy-ip>:8000/api/v1/printers`).

## 2. Docker Compose

```yaml
services:
  easyprint-bambuddy-shim:
    image: ghcr.io/fcolasuonno/bambuddy-octoprint-shim:latest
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

## 3. Prusa EasyPrint Settings

- **Enable direct access to printer over LAN:** Checked
- **Interface:** `OctoPrint`
- **Host / IP:** `http://<your-docker-host-ip>:5005`
- **API Key:** Must match `SHIM_API_KEY`

### Browser Security Notes (CORS & Local Network Access)

- **CORS:** Enabled in `main.py` via `CORSMiddleware` so browser preflight (`OPTIONS`) requests from `printables.com` / `easyprint.prusa3d.com` succeed.
- **Local Network Access:** Chrome/Brave will prompt to allow `printables.com` to connect to devices on your local network—click **Allow**.
- **HTTPS Reverse Proxy:** If your browser blocks mixed-content `https://` → `http://` requests, place the shim behind a reverse proxy (e.g., Caddy) on an internal HTTPS subdomain.

## 4. Docker Image Publishing

The GitHub Actions workflow in `.github/workflows/docker-publish.yml` automatically builds and publishes multi-architecture images (`linux/amd64`, `linux/arm64`) to GitHub Container Registry (`ghcr.io/fcolasuonno/bambuddy-octoprint-shim`) on pushes to `main` and version tags (`v*.*.*`).
