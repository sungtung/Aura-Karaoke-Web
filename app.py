from flask import Flask, request, jsonify, render_template
import re, json, urllib.request, urllib.parse, socket
from state import app_state

def get_local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

def build_qr_url(data: str, size: int = 260) -> str:
    return f"https://api.qrserver.com/v1/create-qr-code/?size={size}x{size}&qzone=2&data={urllib.parse.quote_plus(data)}"

app = Flask(__name__)

# --- Helper Functions ---
def extract_video_id(url: str) -> str | None:
    if not url: return None
    import re
    match = re.search(r"(?:v=|\/)([0-9A-Za-z_-]{11}).*", url)
    return match.group(1) if match else None

def is_video_embeddable(vid: str) -> bool:
    try:
        req = urllib.request.Request(f"https://www.youtube.com/watch?v={vid}", headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        with urllib.request.urlopen(req, timeout=4) as r:
            html = r.read().decode('utf-8')
            if '"status":"UNPLAYABLE"' in html or '"status":"LOGIN_REQUIRED"' in html or '"playableInEmbed":false' in html:
                return False
    except Exception:
        pass # Fallback to oEmbed

    url = f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={vid}&format=json"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=4) as r:
            return True
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404):
            return False
        return True
    except Exception:
        return True

def get_video_info(vid: str) -> dict:
    info = {"videoId": vid, "title": f"Video {vid}", "author": "", "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", "url": f"https://www.youtube.com/watch?v={vid}"}
    url = f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={vid}&format=json"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=4) as r:
            data = json.loads(r.read().decode('utf-8'))
            info["title"] = data.get("title", info["title"])
            info["author"] = data.get("author_name", "")
    except Exception:
        pass
    return info

# --- Routes: Frontend Views ---
@app.route("/")
def remote():
    return render_template("remote.html")

@app.route("/player")
def player():
    return render_template("player.html")

# --- Routes: Mobile Remote API ---
@app.route("/search")
def search():
    q = request.args.get("q", "").strip()
    lock = request.args.get("lock", "").strip()
    if not q: return jsonify(ok=True, items=[])
    term = (lock + " " + q).strip() if lock else q
    
    try:
        req = urllib.request.Request(f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(term)}&hl=th", headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(req, timeout=5).read().decode('utf-8')
        
        jtxt = ""
        m = re.search(r"ytInitialData\"\s*:\s*(\{.+?\})\s*[,<]", html, re.S)
        if m: jtxt = m.group(1)
        else:
            m2 = re.search(r"var ytInitialData\s*=\s*(\{.+?\});", html, re.S)
            if m2: jtxt = m2.group(1)
            
        items = []
        if jtxt:
            data = json.loads(jtxt)
            def walk(o):
                if isinstance(o, dict):
                    if "videoRenderer" in o:
                        vr = o["videoRenderer"]
                        vid = vr.get("videoId")
                        if not vid: return
                        title = ((vr.get("title",{}).get("runs") or [{}])[0]).get("text","")
                        author = ((vr.get("ownerText",{}).get("runs") or [{}])[0]).get("text","")
                        ths = (vr.get("thumbnail",{}).get("thumbnails") or [])
                        thumb = (ths[-1].get("url","") if ths else "").replace("&amp;","&")
                        items.append({
                            "videoId": vid, "title": title, "author": author,
                            "thumbnail": thumb or f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                            "url": f"https://www.youtube.com/watch?v={vid}"
                        })
                    else:
                        for v in o.values(): walk(v)
                elif isinstance(o, list):
                    for v in o: walk(v)
            walk(data)
            
        return jsonify(ok=True, items=items[:18])
    except Exception as e:
        return jsonify(ok=False, error=str(e))

@app.route("/enqueue", methods=["POST"])
def enqueue():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    vid = extract_video_id(url)
    if not vid: return jsonify(ok=False, error="URL ไม่ถูกต้อง")
    
    if not is_video_embeddable(vid):
        return jsonify(ok=False, error="คลิปนี้ติดลิขสิทธิ์ กรุณาเลือกคลิปอื่น")
        
    info = get_video_info(vid)
    app_state.enqueue(info)
    
    # Auto-play if idle
    if not app_state.current_song and app_state.playback_status in ("stopped", "idle"):
        app_state.playback_status = "next_requested"
        
    return jsonify(ok=True, size=len(app_state.queue))

@app.route("/queue")
def get_queue():
    return jsonify(ok=True, items=app_state.get_queue())

@app.route("/admin/queue-move", methods=["POST"])
def queue_move():
    data = request.get_json(silent=True) or {}
    app_state.move_queue(data.get("index", -1), data.get("direction", ""))
    return jsonify(ok=True)

@app.route("/admin/queue-delete", methods=["POST"])
def queue_delete():
    data = request.get_json(silent=True) or {}
    app_state.remove_queue(data.get("index", -1))
    return jsonify(ok=True)

@app.route("/admin/play", methods=["POST"])
def play():
    app_state.playback_status = "playing"
    return jsonify(ok=True)

@app.route("/admin/stop", methods=["POST"])
def stop():
    app_state.playback_status = "paused"
    return jsonify(ok=True)

@app.route("/admin/next", methods=["POST"])
def next_song():
    app_state.playback_status = "next_requested"
    return jsonify(ok=True)

# --- Routes: TV Player API (Sync) ---
@app.route("/api/player/sync", methods=["POST"])
def player_sync():
    # TV Player pinging backend every second to get state and instructions
    data = request.get_json(silent=True) or {}
    player_status = data.get("status") # 'ended', 'playing', 'paused', 'idle'
    
    # Common data for all responses
    base_data = {
        "queue": app_state.queue,
        "queue_next": app_state.queue[0] if app_state.queue else None,
        "current_song": app_state.current_song,
        "volume": app_state.volume,
        "qr_url": build_qr_url(request.host_url, size=500),
        "search_open": getattr(app_state, "search_panel_open", False),
        "qr_open": getattr(app_state, "qr_dialog_open", False)
    }

    # 1. Handle "next_requested" from admin
    if app_state.playback_status == "next_requested":
        app_state.playback_status = "playing"
        next_item = app_state.pop_next()
        app_state.current_song = next_item
        base_data.update({"command": "play_new", "song": next_item, "queue": app_state.queue, "queue_next": app_state.queue[0] if app_state.queue else None, "current_song": app_state.current_song})
        return jsonify(**base_data)
        
    # 2. Handle natural song end
    if player_status == "ended" or (player_status == "idle" and app_state.current_song is None):
        if len(app_state.queue) > 0:
            next_item = app_state.pop_next()
            app_state.current_song = next_item
            app_state.playback_status = "playing"
            base_data.update({"command": "play_new", "song": next_item, "queue": app_state.queue, "queue_next": app_state.queue[0] if app_state.queue else None, "current_song": app_state.current_song})
            return jsonify(**base_data)
        else:
            app_state.current_song = None
            base_data.update({"command": "idle", "current_song": None})
            return jsonify(**base_data)
            
    # 3. Handle playback state mismatches
    if app_state.playback_status == "playing":
        if player_status == "idle" and app_state.current_song:
            base_data.update({"command": "play_new", "song": app_state.current_song})
            return jsonify(**base_data)
        if player_status == "paused":
            base_data.update({"command": "play"})
            return jsonify(**base_data)
            
    if app_state.playback_status == "paused" and player_status == "playing":
        base_data.update({"command": "pause"})
        return jsonify(**base_data)
        
    # Just return current state
    base_data.update({"command": "none"})
    return jsonify(**base_data)

# --- Routes: Admin and Mock Endpoints for Mobile UI ---
@app.route("/admin")
def admin():
    return render_template("admin.html")

@app.route("/admin/login", methods=["POST"])
def admin_login():
    data = request.get_json(silent=True) or {}
    pwd = data.get("password", "")
    if pwd == "55555":
        return jsonify(ok=True, token="ok")
    return jsonify(ok=False, error="wrong password"), 401

@app.route("/volume", methods=["GET", "POST"])
def volume_api():
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        v = data.get("volume")
        try: v = max(0, min(100, int(v)))
        except Exception: return jsonify(ok=False, error="invalid volume"), 400
        app_state.volume = v
        return jsonify(ok=True, volume=v)
    return jsonify(ok=True, volume=app_state.volume)

@app.route("/admin/playback-status")
def admin_playback_status():
    status = app_state.playback_status
    if not app_state.current_song:
        return jsonify(status="stopped")
    return jsonify(status="paused" if status == "paused" else "playing")



@app.route("/toggle-search", methods=["POST"])
def toggle_search():
    app_state.search_panel_open = not getattr(app_state, "search_panel_open", False)
    return jsonify(ok=True, open=app_state.search_panel_open)

@app.route("/search-state")
def search_state():
    return jsonify(open=getattr(app_state, "search_panel_open", False))

@app.route("/toggle-qr", methods=["POST"])
def toggle_qr():
    app_state.qr_dialog_open = not getattr(app_state, "qr_dialog_open", False)
    return jsonify(ok=True, open=app_state.qr_dialog_open)



@app.route("/admin/play-now", methods=["POST"])
def admin_play_now():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    vid = extract_video_id(url)
    if not vid: return jsonify(ok=False, error="URL ไม่ถูกต้อง")
    info = get_video_info(vid)
    app_state.current_song = info
    app_state.playback_status = "next_requested"
    return jsonify(ok=True)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
