"""Private same-origin bridge to the existing AI-Walk laboratories."""
import http.client
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit
from fastapi import APIRouter, Request, HTTPException
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response

ROOT = Path(__file__).resolve().parents[2]
TRAINING = ROOT / 'riddle_training'
SERVICES = {
    'training': (8003, TRAINING/'training_lab', ROOT/'.venv/bin/python'),
    'photographic': (8004, TRAINING/'photographic_lab', TRAINING/'photographic_lab/.venv/bin/python'),
}
LOCK = threading.Lock()
PROCESSES = {}
router = APIRouter()


def upstream(port, method, path, body=None, timeout=600):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=timeout)
    headers = {'Accept': '*/*'}
    if body is not None:
        headers.update({'Content-Type':'application/json', 'Origin':f'http://127.0.0.1:{port}'})
    try:
        conn.request(method, '/' + path, body=body, headers=headers)
        res = conn.getresponse()
        return res.status, res.getheader('Content-Type','application/json'), res.read()
    finally:
        conn.close()


def ensure_service(name):
    port, folder, python = SERVICES[name]
    def ready():
        try:
            status, _, data = upstream(port, 'GET', '', timeout=1)
            if status != 200 or b'laboratory' not in data.lower():
                raise RuntimeError(f'Port {port} is occupied by an unexpected service.')
            return True
        except (ConnectionRefusedError, TimeoutError, OSError):
            return False
    with LOCK:
        if ready(): return port
        proc = PROCESSES.get(name)
        if proc is None or proc.poll() is not None:
            if not python.is_file() or not (folder/'lab.py').is_file():
                raise RuntimeError(f'Missing existing laboratory files: {folder}')
            logpath = folder/'connected-server.log'
            with logpath.open('ab') as log:
                proc = subprocess.Popen([str(python), '-u', str(folder/'lab.py')], cwd=str(folder), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            PROCESSES[name] = proc
        for _ in range(60):
            if ready(): return port
            if proc.poll() is not None: break
            time.sleep(.25)
        raise RuntimeError(f'Laboratory could not start. Check {folder}/connected-server.log')


def page(name, data):
    html = data.decode('utf-8')
    prefix = f'/laboratories/{name}'
    html = re.sub(r'<a\b[^>]*href=[\'"]http://(?:127\.0\.0\.1|localhost):8002/[^\'"]*[\'"][^>]*>.*?</a>', '', html, flags=re.I|re.S)
    # Rewrite only the known request helpers, leaving all experiment logic intact.
    if name == 'training':
        html, n = re.subn(r"fetch\(\s*(['\"])/api/\1\s*\+", f"fetch('{prefix}/api/'+", html)
        if not n: raise RuntimeError('Training laboratory API helper not recognised.')
    else:
        html, n = re.subn(r'fetch\(\s*path\s*,', f"fetch('{prefix}'+path,", html)
        html, m = re.subn(r"fetch\(\s*(['\"])/models\1", f"fetch('{prefix}/models'", html)
        if not n or not m: raise RuntimeError('Photographic laboratory API helpers not recognised.')
    nav = '<link rel="stylesheet" href="/static/navigation.css"><script src="/static/navigation.js" defer></script><nav id="navigation" class="experiment-nav" aria-label="Experiments"></nav>'
    html, n = re.subn(r'(<main\b[^>]*>)', lambda m:m.group(1)+nav, html, count=1, flags=re.I)
    if not n: raise RuntimeError('Laboratory main element not recognised.')
    return html.encode('utf-8')


def forward(name, method, path, body):
    port = ensure_service(name)
    status, typ, data = upstream(port, method, path, body)
    if path == '' and status == 200: data = page(name, data)
    return Response(data, status_code=status, headers={'Content-Type':typ,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})


def allowed(name, method, path):
    if method == 'GET' and path == '': return True
    if name == 'training':
        if method == 'GET': return path in ('api/init','api/runs') or bool(re.fullmatch(r'api/run/\d{8}-\d{6}-[a-f0-9]{6}',path))
        return method == 'POST' and path in ('api/draft','api/preview','api/train','api/generate','api/rate')
    return (method == 'GET' and path == 'models') or (method == 'POST' and path in ('translate','compare'))


@router.api_route('/laboratories/{name}', methods=['GET','POST'])
@router.api_route('/laboratories/{name}/{path:path}', methods=['GET','POST'])
async def laboratory(request: Request, name: str, path: str = ''):
    if name not in SERVICES or not allowed(name, request.method, path): raise HTTPException(404,'Unknown laboratory endpoint')
    body = None
    if request.method == 'POST':
        origin = request.headers.get('origin')
        host = request.headers.get('host','').lower()
        if request.headers.get('sec-fetch-site') == 'cross-site' or (origin and (urlsplit(origin).scheme not in ('http','https') or urlsplit(origin).netloc.lower() != host)):
            raise HTTPException(403,'Only same-origin laboratory requests allowed')
        if request.headers.get('content-type','').split(';')[0].strip().lower() != 'application/json': raise HTTPException(415,'JSON required')
        chunks = bytearray()
        async for chunk in request.stream():
            chunks.extend(chunk)
            if len(chunks)>22_000_000: raise HTTPException(413,'Request too large')
        body = bytes(chunks)
    try:
        return await run_in_threadpool(forward,name,request.method,path,body)
    except Exception as exc:
        raise HTTPException(503, f'Laboratory connection failed: {exc}') from exc
