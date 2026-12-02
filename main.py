import hmac
import os
import httpx
from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

app = FastAPI(title="EasyPrint-to-Bambuddy OctoPrint Shim")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allows Printables / EasyPrint browser origins
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
    max_age=86400,
)


@app.middleware("http")
async def add_private_network_access_header(request: Request, call_next):
    response = await call_next(request)
    if request.headers.get("access-control-request-private-network") == "true":
        response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response

BAMBUDDY_URL = os.getenv("BAMBUDDY_URL", "http://127.0.0.1:8000").rstrip("/")
BAMBUDDY_API_KEY = os.getenv("BAMBUDDY_API_KEY", "")
SHIM_API_KEY = os.getenv("SHIM_API_KEY", "").strip()
if not SHIM_API_KEY:
    raise RuntimeError("SHIM_API_KEY environment variable must be set and non-empty")
TARGET_PRINTER_ID = int(os.getenv("TARGET_PRINTER_ID", "1"))
AUTO_QUEUE = os.getenv("AUTO_QUEUE", "true").lower() == "true"


def verify_octoprint_key(x_api_key: str | None):
    if not x_api_key or not hmac.compare_digest(x_api_key, SHIM_API_KEY):
        raise HTTPException(status_code=403, detail="Invalid OctoPrint API Key")


@app.get("/api/version")
async def octoprint_version(x_api_key: str | None = Header(default=None)):
    verify_octoprint_key(x_api_key)
    return {
        "api": "0.1",
        "server": "1.10.3",
        "text": "OctoPrint 1.10.3 (Bambuddy Bridge)",
    }


@app.get("/api/printer")
async def octoprint_printer_state(x_api_key: str | None = Header(default=None)):
    verify_octoprint_key(x_api_key)
    return {
        "state": {
            "text": "Operational",
            "flags": {
                "operational": True,
                "paused": False,
                "printing": False,
                "cancelling": False,
                "pausing": False,
                "sdReady": True,
                "error": False,
                "ready": True,
                "closedOrError": False,
            },
        }
    }


@app.get("/api/files")
async def octoprint_files(x_api_key: str | None = Header(default=None)):
    verify_octoprint_key(x_api_key)
    return {"files": [], "free": 10737418240}


@app.post("/api/files/local")
async def upload_file_local(
    file: UploadFile = File(...),
    print: str = Form(default="false"),
    select: str = Form(default="false"),
    x_api_key: str | None = Header(default=None),
):
    verify_octoprint_key(x_api_key)

    file_bytes = await file.read()
    filename = file.filename or "easyprint_job.gcode"
    should_print = (print.lower() == "true") or AUTO_QUEUE

    headers = {"X-API-Key": BAMBUDDY_API_KEY}

    async with httpx.AsyncClient(timeout=60.0) as client:
        # 1. Upload file to Bambuddy Library
        files = {"file": (filename, file_bytes, "application/octet-stream")}
        upload_resp = await client.post(
            f"{BAMBUDDY_URL}/api/v1/library/files",
            headers=headers,
            files=files,
        )
        if upload_resp.status_code not in (200, 201):
            raise HTTPException(
                status_code=502,
                detail=f"Bambuddy library upload failed: {upload_resp.text}",
            )

        library_data = upload_resp.json()
        library_file_id = library_data.get("id")

        # 2. Optionally enqueue to target X1C printer
        queue_result = None
        if should_print and library_file_id is not None:
            queue_payload = {
                "library_file_id": library_file_id,
                "printer_id": TARGET_PRINTER_ID,
                "quantity": 1,
            }
            q_resp = await client.post(
                f"{BAMBUDDY_URL}/api/v1/queue/",
                headers={**headers, "Content-Type": "application/json"},
                json=queue_payload,
            )
            if q_resp.status_code in (200, 201):
                queue_result = q_resp.json()

    return JSONResponse(
        status_code=201,
        content={
            "files": {
                "local": {
                    "name": filename,
                    "origin": "local",
                    "refs": {
                        "resource": f"/api/files/local/{filename}",
                    },
                }
            },
            "done": True,
            "bambuddy_library_id": library_file_id,
            "bambuddy_queued": queue_result is not None,
        },
    )
