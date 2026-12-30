"""Charlotte Daily — web app front end for TikTok review + real posting."""
from __future__ import annotations
import os
import secrets
import hashlib
import urllib.parse
import requests
from flask import Flask, session, redirect, request, render_template, url_for, flash

ROOT = os.path.dirname(os.path.abspath(__file__))
AGENT = os.path.dirname(ROOT)

from dotenv import load_dotenv
load_dotenv(os.path.join(AGENT, ".env"))

CK = os.environ.get("TIKTOK_CLIENT_KEY", "")
CS = os.environ.get("TIKTOK_CLIENT_SECRET", "")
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
        mp4 = os.path.join(ROOT, "sample.mp4")
        if not os.path.exists(mp4):
            flash("sample.mp4 not found in app folder.")
            return redirect(url_for("dashboard"))
        caption = f"{city.title()} Daily - local news & events #{city.lower()} #fyp #foryou"
        pid = _direct_post(mp4, caption, session["access_token"])
        flash(f"Posted to your TikTok! publish_id={pid}")
    except Exception as ex:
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
    if init.status_code != 200:
        raise RuntimeError(f"TikTok init {init.status_code}: {init.text}")
    d = init.json()["data"]
    with open(path, "rb") as f:
        requests.put(d["upload_url"], data=f.read(), timeout=120, headers={
            "Content-Type": "video/mp4", "Content-Length": str(size),
            "Content-Range": f"bytes 0-{size-1}/{size}"})
    return d["publish_id"]


@app.route("/tiktoknRWbyuVq0r5h2AO0q78vYLKecXJG6B1A.txt")
def _tiktok_verify():
    return ("tiktok-developers-site-verification=nRWbyuVq0r5h2AO0q78vYLKecXJG6B1A",
            200, {"Content-Type": "text/plain"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, debug=True)


_TERMS_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Terms of Service - Charlotte Daily</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>body{font-family:system-ui,Arial,sans-serif;max-width:760px;margin:40px auto;padding:0 20px;line-height:1.6;color:#1a1a2e}h1{color:#0E2040}a{color:#0E7882}</style>
</head><body>
<h1>Terms of Service</h1>
<p>Last updated: December 29, 2026</p>
<p>Charlotte Daily ("the Service") builds short daily local news and events videos and, at the account owner's request, posts them to that owner's own TikTok account.</p>
<h2>1. Use of the Service</h2>
<p>You may use the Service only with a TikTok account you own or are authorized to manage. You are responsible for content posted through your account.</p>
<h2>2. TikTok integration</h2>
<p>The Service uses TikTok's Login Kit and Content Posting API. It is not affiliated with, endorsed by, or sponsored by TikTok. You authorize the Service to post videos to your connected account and can revoke this access at any time in your TikTok settings.</p>
<h2>3. Content</h2>
<p>Videos are assembled from publicly available local news and event sources. You are responsible for reviewing content posted to your account.</p>
<h2>4. Disclaimer</h2>
<p>The Service is provided "as is" without warranties of any kind. We are not liable for damages arising from its use.</p>
<h2>5. Changes</h2>
<p>We may update these terms. Continued use means you accept the updated terms.</p>
<h2>6. Contact</h2>
<p>Questions: hkoirala09@gmail.com</p>
<p><a href="/">Home</a> &middot; <a href="/privacy">Privacy Policy</a></p>
</body></html>"""

_PRIVACY_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Privacy Policy - Charlotte Daily</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>body{font-family:system-ui,Arial,sans-serif;max-width:760px;margin:40px auto;padding:0 20px;line-height:1.6;color:#1a1a2e}h1{color:#0E2040}a{color:#0E7882}</style>
</head><body>
<h1>Privacy Policy</h1>
<p>Last updated: December 29, 2026</p>
<p>This policy explains what information Charlotte Daily ("the Service") collects and how it is used.</p>
<h2>1. Information we collect</h2>
<p>When you connect your TikTok account, we receive an access token and basic profile information (such as your TikTok open id and display name) via TikTok's Login Kit. We do not collect your TikTok password.</p>
<h2>2. How we use it</h2>
<p>We use the access token only to post videos to your own TikTok account at your request, and basic profile information to show which account is connected. We do not sell your information or share it for advertising.</p>
<h2>3. Storage</h2>
<p>Access tokens are held only for the active session needed to post on your behalf. You can revoke the Service's access at any time in your TikTok account settings, which immediately ends our ability to post.</p>
<h2>4. Third parties</h2>
<p>The Service interacts with TikTok's APIs. Your use of TikTok is governed by TikTok's own privacy policy.</p>
<h2>5. Data deletion</h2>
<p>To request deletion of data associated with your use of the Service, email hkoirala09@gmail.com.</p>
<h2>6. Contact</h2>
<p>Questions: hkoirala09@gmail.com</p>
<p><a href="/">Home</a> &middot; <a href="/terms">Terms of Service</a></p>
</body></html>"""


@app.route("/terms")
@app.route("/terms.html")
def _terms():
    return _TERMS_HTML


@app.route("/privacy")
@app.route("/privacy.html")
def _privacy():
    return _PRIVACY_HTML


@app.route("/tiktoklAGfdVZwKIHUkFWHAdIKLZnTqZfHE6OZ.txt")
def _tiktok_verify_new_domain():
    return ("tiktok-developers-site-verification=lAGfdVZwKIHUkFWHAdIKLZnTqZfHE6OZ",
            200, {"Content-Type": "text/plain"})
