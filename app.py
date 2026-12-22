import os
import subprocess
import uuid
from functools import wraps

from flask import Flask, jsonify, request, send_from_directory

app = Flask(__name__)

API_KEY = os.environ.get("API_KEY", "")
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")
DATA_DIR = os.environ.get("DATA_DIR", "/data")
OUT_DIR = os.path.join(DATA_DIR, "out")
TMP_DIR = os.path.join(DATA_DIR, "tmp")
COOKIES = os.environ.get("YTDLP_COOKIES_FILE", "")  # optional cookies.txt path
os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(TMP_DIR, exist_ok=True)


def require_key(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not API_KEY or request.headers.get("X-API-Key") != API_KEY:
            return jsonify({"error": "unauthorized"}), 401
        return fn(*args, **kwargs)
    return wrapper


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout)[-1500:])
    return p


def fetch(url, dest):
    run(["curl", "-fsSL", "-o", dest, url])


@app.get("/health")
def health():
    return jsonify({"ok": True})


@app.post("/process-video")
@require_key
def process_video():
    body = request.get_json(force=True)
    video_id = body.get("videoId")
    logo_url = body.get("logoUrl")
    outro_url = body.get("outroUrl")
    if not video_id:
        return jsonify({"error": "videoId required"}), 400

    job = uuid.uuid4().hex[:12]
    work = os.path.join(TMP_DIR, job)
    os.makedirs(work, exist_ok=True)
    src = os.path.join(work, "src.mp4")
    out_name = f"{video_id}_{job}.mp4"
    out_path = os.path.join(OUT_DIR, out_name)

    try:
        ytdlp = ["yt-dlp", "-f", "bv*[height<=1080]+ba/b[height<=1080]", "--merge-output-format", "mp4",
                 "-o", src, f"https://www.youtube.com/watch?v={video_id}"]
        if COOKIES and os.path.exists(COOKIES):
            ytdlp[1:1] = ["--cookies", COOKIES]
        run(ytdlp)

        scale = "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30"
        inputs = ["-i", src]
        chains = [f"[0:v]{scale},eq=contrast=1.05:saturation=1.1[v0b]"]
        idx = 1
        last_v = "v0b"

        if logo_url:
            logo = os.path.join(work, "logo.png")
            fetch(logo_url, logo)
            inputs += ["-i", logo]
            chains.append(f"[{idx}:v]scale=120:-1[logo]")
            chains.append(f"[{last_v}][logo]overlay=W-w-20:H-h-20[v0]")
            last_v = "v0"
            idx += 1

        chains.append(f"[0:a]loudnorm,aresample=44100,aformat=channel_layouts=stereo[a0]")

        if outro_url:
            outro = os.path.join(work, "outro.mp4")
            fetch(outro_url, outro)
            inputs += ["-i", outro]
            chains.append(f"[{idx}:v]{scale}[v1]")
            chains.append(f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo[a1]")
            chains.append(f"[{last_v}][a0][v1][a1]concat=n=2:v=1:a=1[v][a]")
            vmap, amap = "[v]", "[a]"
        else:
            vmap, amap = f"[{last_v}]", "[a0]"

        run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(chains),
             "-map", vmap, "-map", amap, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
             "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out_path])
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        subprocess.run(["rm", "-rf", work])

    base = PUBLIC_BASE_URL or request.host_url.rstrip("/")
    return jsonify({"status": "done", "jobId": job, "downloadUrl": f"{base}/files/{out_name}"})


@app.get("/files/<path:name>")
@require_key
def files(name):
    return send_from_directory(OUT_DIR, name, as_attachment=True)
