"""Charlotte Daily — web app front end for TikTok review + real posting.

Gives a real website with:
  /            product homepage
  /login       "Login with TikTok" -> OAuth (PKCE)
  /callback    OAuth redirect; stores token in session
  /dashboard   shows the account, a "Post today's video" button
  /post        builds + direct-posts one city's video via the pipeline

Run locally:  python app.py   (http://localhost:8080)
In prod: served behind HTTPS on your own domain.
"""
from __future__ import annotations
import os
import sys
import hashlib
import secrets
import urllib.parse
import requests
from flask import Flask, session, redirect, request, render_template, url_for, flash

# reuse the existing pipeline in ../src
ROOT = os.path.dirname(os.path.abspath(__file__))
AGENT = os.path.dirname(ROOT)  # charlotte-tiktok-agent
sys.path.insert(0, os.path.join(AGENT, "src"))

from dotenv import load_dotenv
load_dotenv(os.path.join(AGENT, ".env"))

CK = os.environ.get("TIKTOK_CLIENT_KEY", "")
CS = os.environ.get("TIKTOK_CLIENT_SECRET", "")
# The public redirect URI — must match what you register in the TikTok app.
REDIRECT = os.environ.get("TIKTOK_REDIRECT", "https://YOURDOMAIN/callback")
SCOPES = "user.info.basic,video.publish,video.upload"
BASE = "https://open.tiktokapis.com/v2"

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET", secrets.token_hex(16))


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/login")
def login():
    verifier = secrets.token_urlsafe(64)[:128]
    session["cv"] = verifier
    challenge = hashlib.sha256(verifier.encode()).hexdigest()
    url = "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode({
        "client_key": CK, "response_type": "code", "scope": SCOPES,
        "redirect_uri": REDIRECT, "state": secrets.token_hex(8),
        "code_challenge": challenge, "code_challenge_method": "S256",
    })
    return redirect(url)


@app.route("/callback")
def callback():
    code = request.args.get("code", "")
    if not code:
        flash("No authorization code returned.")
        return redirect(url_for("index"))
    tok = requests.post(f"{BASE}/oauth/token/", data={
        "client_key": CK, "client_secret": CS, "code": code,
        "grant_type": "authorization_code", "redirect_uri": REDIRECT,
        "code_verifier": session.get("cv", ""),
    }, timeout=20).json()
    if "access_token" not in tok:
        flash(f"Login failed: {tok}")
        return redirect(url_for("index"))
    session["access_token"] = tok["access_token"]
    session["refresh_token"] = tok.get("refresh_token", "")
    session["open_id"] = tok.get("open_id", "")
    return redirect(url_for("dashboard"))


@app.route("/dashboard")
def dashboard():
    if "access_token" not in session:
        return redirect(url_for("index"))
    return render_template("dashboard.html", open_id=session.get("open_id", ""))


@app.route("/post", methods=["POST"])
def post():
    if "access_token" not in session:
        return redirect(url_for("index"))
    city = request.form.get("city", "charlotte")
    try:
        import yaml, tempfile, datetime as dt
        import collect as collect_mod
        import script as script_mod
        import voice as voice_mod
        import broll as broll_mod
        import assemble as assemble_mod

        cfg = yaml.safe_load(open(os.path.join(AGENT, "config.yaml")))
        cfg["city_name"] = city.title()
        cfg["sources"]["ticketmaster"]["dma_city"] = city.title()
        cfg["caption_suffix"] = f"#{city.lower()} #fyp #foryou #comment #follow"

        items = collect_mod.collect(cfg)
        data = script_mod.write_script(cfg, items)
        cap = (data.get("caption", "") + " " + cfg["caption_suffix"]).strip()
        out = os.path.join(AGENT, "out", "web", dt.date.today().isoformat())
        os.makedirs(out, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out) as work:
            mp3 = os.path.join(work, "v.mp3")
            marks = voice_mod.synth(cfg, data["script"], mp3)
            clips = broll_mod.fetch(cfg, data["broll_keywords"], work)
            mp4 = os.path.join(out, "video.mp4")
            assemble_mod.build(cfg, clips, mp3, marks, work, mp4)

        pid = _direct_post(mp4, cap, session["access_token"])
        flash(f"Posted! publish_id={pid}")
    except Exception as ex:  # noqa: BLE001
        flash(f"Error: {ex}")
    return redirect(url_for("dashboard"))


def _direct_post(path, caption, token):
    size = os.path.getsize(path)
    h = {"Authorization": f"Bearer {token}",
         "Content-Type": "application/json; charset=UTF-8"}
    init = requests.post(f"{BASE}/post/publish/video/init/", headers=h, json={
        "post_info": {"title": caption[:150], "privacy_level": "SELF_ONLY",
                      "disable_comment": False},
        "source_info": {"source": "FILE_UPLOAD", "video_size": size,
                        "chunk_size": size, "total_chunk_count": 1},
    }, timeout=30)
    init.raise_for_status()
    d = init.json()["data"]
    with open(path, "rb") as f:
        requests.put(d["upload_url"], data=f.read(), timeout=120, headers={
            "Content-Type": "video/mp4", "Content-Length": str(size),
            "Content-Range": f"bytes 0-{size-1}/{size}"})
    return d["publish_id"]


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, debug=True)


@app.route("/tiktoknRWbyuVq0r5h2AO0q78vYLKecXJG6B1A.txt")
def _tiktok_verify():
    return (
        "tiktok-developers-site-verification=nRWbyuVq0r5h2AO0q78vYLKecXJG6B1A",
        200,
        {"Content-Type": "text/plain"},
    )
