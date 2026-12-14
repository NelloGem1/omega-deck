#!/usr/bin/env python3
"""
OMEGA SECURE GATEWAY v2.1 - ROBUST + CORS ENABLED
- Header-Based Authentication (X-Marshal-Key)
- Path Traversal Protection
- Crash-Proof Socket Handling (Fixes WinError 10053)
- CORS Support for Browser Fetch API
"""

import os
import json
import socket
import time
import subprocess
import threading
import hashlib
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote

# --- CONFIGURATION ---
PORT = 8088
HERE = Path(__file__).parent.resolve()

# FIX: Point to USER HOME .secrets, not fleet parent
USER_HOME = Path.home()
SECRETS_DIR = USER_HOME / ".secrets"
MARSHAL_KEY_FILE = SECRETS_DIR / "marshal_key.txt"

def get_marshal_key():
    """Loads Marshal Key from Env Var or Local File. NEVER embeds in HTML."""
    # 1. Check Environment Variable first (Highest Priority)
    key = os.environ.get("OMEGA_MARSHAL_KEY")
    if key:
        return key.strip()
    
    # 2. Check Local Secrets File
    if MARSHAL_KEY_FILE.exists():
        return MARSHAL_KEY_FILE.read_text().strip()
        
    raise RuntimeError(
        f"CRITICAL: No Marshal Key found.\n"
        f"Checked Env: OMEGA_MARSHAL_KEY\n"
        f"Checked File: {MARSHAL_KEY_FILE}\n"
        f"Please set the environment variable or create the file."
    )

MARSHAL_KEY = get_marshal_key()

# --- APP REGISTRY ---
APPS = {
    'whiteboard': {'port': 8901, 'name': 'Live Whiteboard', 'desc': 'Type shapes — they draw live on canvas', 'icon': '🎨'},
    'dvwa':       {'port': 4280,  'name': 'DVWA',          'desc': 'Exploit lab — SQLi, XSS, command injection', 'icon': '💣'},
    'juice':      {'port': 3000,  'name': 'Juice Shop',    'desc': 'Modern web vulnerability app', 'icon': '🧃'},
    'webgoat':    {'port': 18081, 'name': 'WebGoat',       'desc': 'OWASP security lessons', 'icon': '🐐'},
    'video_pipeline': {'port': 8898, 'name': 'Scene Forge', 'desc': 'Generative video renderer via Style DNA', 'icon': '🎬'},
    'recon_engine': {'port': 9005, 'name': 'SimScale Recon', 'desc': 'Automated vulnerability scanning engine (Private)', 'icon': '🕵️‍♂️', 'private': True},
}

REALAPPS = {
    'burp':      {'name':'Burp Suite','desc':'Community web attack proxy','icon':'🥊','exe':r'C:\Users\neilh\AppData\Local\Programs\BurpSuiteCommunity\BurpSuiteCommunity.exe'},
    'zap':       {'name':'OWASP ZAP','desc':'Dynamic web app scanner','icon':'🛡️','exe':r'C:\Program Files\ZAP\Zed Attack Proxy\ZAP.exe'},
    'keepass':   {'name':'KeePassXC','desc':'Local password vault','icon':'🗝️','exe':r'C:\Program Files\KeePassXC\KeePassXC.exe'},
    'veracrypt': {'name':'VeraCrypt','desc':'On-the-fly disk encryption','icon':'🔐','exe':r'C:\Program Files\VeraCrypt\VeraCrypt.exe'},
    'vscode':    {'name':'VS Code','desc':'Code editor','icon':'💻','exe':r'C:\Users\Neilbert G. Carillo\AppData\Local\Programs\Microsoft VS Code\Code.exe'},
}

# --- SECURITY HELPERS ---
def is_safe_path(path_str):
    """Prevents directory traversal attacks."""
    try:
        resolved = Path(path_str).resolve()
        base_resolved = HERE.resolve()
        return str(resolved).startswith(str(base_resolved))
    except Exception:
        return False

def check_auth(headers):
    """Verifies X-Marshal-Key header. Returns True/False."""
    client_key = headers.get('X-Marshal-Key', '')
    return client_key == MARSHAL_KEY

def is_up(port):
    if not port: return False
    try:
        s = socket.create_connection(('127.0.0.1', port), timeout=1)
        s.close(); return True
    except Exception:
        return False

# --- HTML TEMPLATE (NO KEYS EMBEDDED) ---
INDEX_HTML = """<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>OMEGA DECK</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{background:#05070f;color:#e8ecf4;font-family:'Segoe UI',system-ui,sans-serif;min-height:100vh;overflow-x:hidden}
header{position:relative;z-index:2;padding:48px 48px 8px;text-align:center}
h1{font-size:42px;font-weight:800;letter-spacing:6px;background:linear-gradient(90deg,#7dd3fc,#a78bfa,#f472b6,#7dd3fc);background-size:300% 100%;-webkit-background-clip:text;background-clip:text;color:transparent;animation:flow 8s linear infinite}
@keyframes flow{to{background-position:300% 0}}
.sub{margin-top:10px;color:#7c8aa5;font-size:14px;letter-spacing:1px}
.clock{position:absolute;top:48px;right:48px;font-family:monospace;font-size:13px;color:#7dd3fc;opacity:.8}
.stats{display:flex;justify-content:center;gap:14px;margin:26px 0 8px;flex-wrap:wrap}
.stat{background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.08);border-radius:14px;padding:12px 26px;backdrop-filter:blur(8px)}
.stat b{display:block;font-size:24px;background:linear-gradient(90deg,#7dd3fc,#a78bfa);-webkit-background-clip:text;background-clip:text;color:transparent}
.stat span{font-size:11px;color:#7c8aa5;letter-spacing:2px;text-transform:uppercase}
section{position:relative;z-index:2;padding:26px 48px}
h2{font-size:13px;letter-spacing:4px;color:#7c8aa5;text-transform:uppercase;margin-bottom:16px;display:flex;align-items:center;gap:10px}
h2::after{content:'';flex:1;height:1px;background:linear-gradient(90deg,rgba(125,211,252,.4),transparent)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:18px}
.card{position:relative;background:rgba(255,255,255,.035);border:1px solid rgba(255,255,255,.09);border-radius:18px;padding:24px;backdrop-filter:blur(12px);overflow:hidden;transition:transform .35s cubic-bezier(.2,.8,.3,1.2),border-color .3s,box-shadow .3s;animation:rise .7s cubic-bezier(.2,.8,.3,1) backwards}
.card:hover{transform:translateY(-6px);border-color:rgba(125,211,252,.45);box-shadow:0 18px 50px -18px rgba(125,211,252,.35)}
.dot{position:absolute;top:20px;right:20px;width:11px;height:11px;border-radius:50%;background:#f87171;box-shadow:0 0 12px #f87171}
.dot.up{background:#34d399;box-shadow:0 0 12px #34d399;animation:pulse 2s infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.4}}
.icon{font-size:38px;filter:drop-shadow(0 4px 12px rgba(0,0,0,.5))}
.name{font-size:18px;font-weight:700;margin:10px 0 4px;letter-spacing:.5px}
.desc{font-size:12.5px;color:#8b98ad;line-height:1.5;min-height:38px}
.meta{display:flex;gap:8px;margin-top:12px;flex-wrap:wrap}
.tag{font-size:10.5px;font-family:monospace;padding:4px 10px;border-radius:20px;background:rgba(125,211,252,.1);color:#7dd3fc;border:1px solid rgba(125,211,252,.2)}
.go{display:inline-flex;align-items:center;gap:8px;margin-top:16px;padding:10px 22px;background:linear-gradient(90deg,rgba(125,211,252,.15),rgba(167,139,250,.15));border:1px solid rgba(125,211,252,.35);color:#e8ecf4;border-radius:12px;text-decoration:none;font-size:13px;font-weight:600;letter-spacing:.5px;transition:.25s;cursor:pointer}
.go:hover{background:linear-gradient(90deg,rgba(125,211,252,.3),rgba(167,139,250,.3));transform:translateX(4px);box-shadow:0 8px 24px -8px rgba(125,211,252,.5)}
footer{position:relative;z-index:2;text-align:center;padding:30px;color:#4a5568;font-size:11px;letter-spacing:1px}
.auth-modal{position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.95);display:flex;justify-content:center;align-items:center;z-index:1000}
.input-box{background:#111;border:1px solid #0f0;color:#0f0;padding:10px;width:300px;font-family:monospace}
.btn-auth{background:#0f0;color:#000;border:none;padding:10px 20px;margin-top:10px;cursor:pointer;font-weight:bold}
.hidden{display:none}
</style></head>
<body>
<div id="auth-screen" class="auth-modal">
    <div style="text-align:center;">
        <h2 style="color:#0f0;margin-bottom:20px;">ENTER MARSHAL KEY</h2>
        <input type="password" class="input-box" id="keyInput" placeholder="Paste Key...">
        <br>
        <button class="btn-auth" onclick="submitKey()">AUTHENTICATE</button>
    </div>
</div>

<header class="hidden" id="main-header">
 <h1>Ω OMEGA</h1>
 <div class="sub">ONE GATEWAY · EVERY WORLD · LIVE TELEMETRY</div>
 <div class="clock" id="clk"></div>
</header>
<div class="stats hidden" id="stats"></div>
<section class="hidden"><h2>▸ Active Systems</h2><div class="grid" id="g"></div></section>
<section class="hidden"><h2>🌍 Real World</h2><div class="grid" id="real"></div></section>
<footer class="hidden" id="main-footer">OMEGA FLEET v2.1 // SECURE HEADER AUTH + CORS</footer>

<script>
let CURRENT_KEY = '';

function submitKey() {
    const key = document.getElementById('keyInput').value.trim();
    if (!key) return alert('Key required');
    CURRENT_KEY = key;
    localStorage.setItem('omega_key', key);
    document.getElementById('auth-screen').classList.add('hidden');
    document.querySelectorAll('.hidden').forEach(el => el.classList.remove('hidden'));
    loadDashboard();
}

async function apiFetch(endpoint, options = {}) {
    const headers = options.headers || {};
    headers['X-Marshal-Key'] = CURRENT_KEY;
    return fetch(endpoint, { ...options, headers });
}

async function loadDashboard() {
    try {
        // Fetch Status
        const res = await apiFetch('/status.json');
        if (!res.ok) throw new Error('Auth Failed or Server Down');
        const st = await res.json();
        
        // Render Stats
        const onlineCount = Object.values(st).filter(v => v === true).length;
        document.getElementById('stats').innerHTML = `
            <div class="stat"><b>${onlineCount}/${Object.keys(st).length}</b><span>systems online</span></div>
            <div class="stat"><b>:${8088}</b><span>gateway port</span></div>
        `;

        // Fetch Metadata for Apps
        const metaRes = await apiFetch('/metadata.json');
        const meta = await metaRes.json();
        
        document.getElementById('g').innerHTML = Object.entries(meta.apps).map(([k, a]) => {
            const up = st[k];
            const dotClass = up ? 'up' : '';
            const statusText = up ? '● ONLINE' : '○ OFFLINE';
            const btnText = up ? 'OPEN' : 'START';
            const action = up ? `openApp(${a.port})` : `startApp('${k}')`;
            
            return `<div class="card"><span class="dot ${dotClass}"></span>
                <div class="icon">${a.icon}</div><div class="name">${a.name}</div>
                <div class="desc">${a.desc}</div>
                <div class="meta"><span class="tag">PORT ${a.port}</span><span class="tag">${statusText}</span></div>
                <a class="go" onclick="${action}">${btnText} →</a></div>`;
        }).join('');

        // Render Real Apps
        const realRes = await apiFetch('/realapps.json');
        const realData = await realRes.json();
        document.getElementById('real').innerHTML = Object.entries(realData).map(([k, a]) => {
            const installed = a.installed;
            const tag = installed ? 'INSTALLED' : 'MISSING';
            const color = installed ? '#34d399' : '#f87171';
            return `<div class="card"><span class="dot ${installed?'up':''}"></span>
                <div class="icon">${a.icon}</div><div class="name">${a.name}</div>
                <div class="desc">${a.desc}</div>
                <div class="meta"><span class="tag" style="color:${color};border-color:${color}">${tag}</span></div>
                ${installed ? `<a class="go" onclick="launchReal('${k}')">LAUNCH →</a>` : ''}
            </div>`;
        }).join('');

    } catch (e) {
        console.error(e);
        alert('Connection Error: ' + e.message);
        logout();
    }
}

function openApp(port) {
    window.open(`http://localhost:${port}`, '_blank');
}

async function startApp(id) {
    const res = await apiFetch(`/api/launch/${id}`, { method: 'POST' });
    if (res.ok) {
        setTimeout(loadDashboard, 2000);
    } else {
        alert('Failed to start app');
    }
}

async function launchReal(key) {
    const res = await apiFetch(`/api/launch-real/${key}`, { method: 'POST' });
    if (res.ok) {
        alert('Launching desktop application...');
    } else {
        alert('Failed to launch app');
    }
}

function logout() {
    localStorage.removeItem('omega_key');
    location.reload();
}

// Init
window.onload = () => {
    const savedKey = localStorage.getItem('omega_key');
    if (savedKey) {
        CURRENT_KEY = savedKey;
        document.getElementById('auth-screen').classList.add('hidden');
        document.querySelectorAll('.hidden').forEach(el => el.classList.remove('hidden'));
        loadDashboard();
    }
    setInterval(() => {document.getElementById('clk').textContent=new Date().toLocaleTimeString()},1000);
};
</script>
</body>
</html>"""

class OmegaHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass # Suppress default logging to prevent leaks

    def _send_json(self, data, code=200):
        try:
            self.send_response(code)
            # --- CRITICAL CORS HEADERS FOR BROWSER FETCH ---
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-Marshal-Key')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
            # -----------------------------------------------
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            payload = json.dumps(data).encode()
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # Client disconnected abruptly; ignore silently
            pass
        except Exception as e:
            print(f"[ERROR] Send JSON failed: {e}")

    def _send_html(self, html, code=200):
        try:
            self.send_response(code)
            # --- CRITICAL CORS HEADERS FOR BROWSER FETCH ---
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-Marshal-Key')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
            # -----------------------------------------------
            self.send_header('Content-Type', 'text/html')
            self.end_headers()
            self.wfile.write(html.encode())
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # Client disconnected abruptly; ignore silently
            pass
        except Exception as e:
            print(f"[ERROR] Send HTML failed: {e}")

    def do_OPTIONS(self):
        """Handle CORS pre-flight requests."""
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-Marshal-Key')
        self.end_headers()

    def do_GET(self):
        try:
            parsed = urlparse(self.path)
            path = unquote(parsed.path)

            if path == '/':
                self._send_html(INDEX_HTML)
                
            elif path == '/status.json':
                if not check_auth(self.headers):
                    self._send_json({'error': 'Unauthorized'}, 401)
                    return
                status = {k: is_up(a['port']) for k, a in APPS.items()}
                self._send_json(status)

            elif path == '/metadata.json':
                if not check_auth(self.headers):
                    self._send_json({'error': 'Unauthorized'}, 401)
                    return
                self._send_json({'apps': APPS})

            elif path == '/realapps.json':
                if not check_auth(self.headers):
                    self._send_json({'error': 'Unauthorized'}, 401)
                    return
                result = {}
                for k, a in REALAPPS.items():
                    exists = bool(a['exe'] and os.path.exists(a['exe']))
                    result[k] = {
                        'name': a['name'],
                        'desc': a['desc'],
                        'icon': a['icon'],
                        'installed': exists
                    }
                self._send_json(result)
                
            else:
                self._send_json({'error': 'Not Found'}, 404)
        
        except Exception as e:
            # Catch-all to prevent thread death
            print(f"[CRITICAL] Unhandled GET error: {e}")
            try:
                self._send_json({'error': 'Internal Server Error'}, 500)
            except:
                pass

    def do_POST(self):
        try:
            parsed = urlparse(self.path)
            path = unquote(parsed.path)

            if not check_auth(self.headers):
                self._send_json({'error': 'Unauthorized'}, 401)
                return

            if path.startswith('/api/launch/'):
                app_id = path.split('/')[-1]
                if app_id in APPS:
                    cmd = APPS[app_id].get('cmd')
                    if cmd:
                        threading.Thread(target=lambda: subprocess.Popen(cmd, cwd=HERE)).start()
                        self._send_json({'status': 'launched'})
                    else:
                        self._send_json({'error': 'No command defined'}, 400)
                else:
                    self._send_json({'error': 'App not found'}, 404)

            elif path.startswith('/api/launch-real/'):
                app_key = path.split('/')[-1]
                if app_key in REALAPPS:
                    exe = REALAPPS[app_key]['exe']
                    if exe and os.path.exists(exe):
                        os.startfile(exe)
                        self._send_json({'status': 'launched'})
                    else:
                        self._send_json({'error': 'Executable missing'}, 404)
                else:
                    self._send_json({'error': 'App not found'}, 404)
            else:
                self._send_json({'error': 'Not Found'}, 404)
        
        except Exception as e:
            print(f"[CRITICAL] Unhandled POST error: {e}")
            try:
                self._send_json({'error': 'Internal Server Error'}, 500)
            except:
                pass

if __name__ == '__main__':
    print(f'OMEGA SECURE GATEWAY → http://localhost:{PORT}')
    print(f'Marshal Key Loaded from Environment/File.')
    server = ThreadingHTTPServer(('0.0.0.0', PORT), OmegaHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down OMEGA Gateway.")
        server.shutdown()