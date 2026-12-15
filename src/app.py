"""启动本机离线实验室；python src/app.py --no-browser --port 8810 可固定端口。"""
import argparse
import json
import multiprocessing
import secrets
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ASSETS = Path(__file__).resolve().parent
ROOT = Path(sys.executable).parent if getattr(sys, 'frozen', False) else ASSETS.parent
FILES = {'/': ('index.html', 'text/html'), '/style.css': ('style.css', 'text/css'),
         **{'/' + s: (s, 'text/javascript') for s in ('app.js', 'plots.js', 'experiments.js')}}
LOCK = threading.Lock()


def encode(x):
    return x.tolist()  # NumPy 数组及标量


def export(name, text):
    folder = ROOT / '导出'
    folder.mkdir(exist_ok=True)
    suffix = Path(name).suffix.lower()
    if suffix not in ('.csv', '.svg'):
        raise ValueError('只支持 CSV 和 SVG')
    stem = ''.join(c for c in Path(name).stem if c.isalnum() or c in ' _-.+')[:80]
    path = folder / f'{time.strftime("%Y%m%d_%H%M%S")}_{stem}_{secrets.token_hex(2)}{suffix}'
    with path.open('x', encoding='utf-8-sig' if suffix == '.csv' else 'utf-8') as f:
        f.write(text.removeprefix('\ufeff'))
    return {'file': str(path)}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, content, mime='application/json', status=200):
        if not isinstance(content, bytes):
            content = json.dumps(content, default=encode, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        route = urlsplit(self.path).path
        if route not in FILES:
            return self.send_error(404)
        name, mime = FILES[route]
        self.send((ASSETS / name).read_bytes(), mime)

    def do_POST(self):
        origin = f'http://127.0.0.1:{self.server.server_port}'
        if (self.headers.get('Host') != origin[7:] or self.headers.get('Origin', origin) != origin
                or self.headers.get('X-Cluster') != 'lab'):
            return self.send_error(403)
        self.server.last_seen = time.monotonic()
        if self.path == '/ping':
            return self.send(True)
        if self.path == '/exit':
            self.server.done = True
            return self.send(True)
        try:
            length = int(self.headers.get('Content-Length', 0))
            if not 0 < length <= 32_000_000:
                raise ValueError('导出内容过大，请缩小实验范围')
            p = json.loads(self.rfile.read(length))
            if self.path == '/save':
                return self.send(export(p['name'], p['text']))
            with LOCK:
                from lab import CATALOG, METHODS, run
                if self.path == '/config':
                    result = dict(catalog=CATALOG, methods=METHODS)
                elif self.path == '/run':
                    result = run(p)
                else:
                    return self.send_error(404)
            self.send(result)
        except (BrokenPipeError, ConnectionResetError):
            return
        except (ValueError, TypeError, KeyError, OSError, RuntimeError, ImportError) as exc:
            self.send({'error': str(exc)}, status=400)


def main():
    parser = argparse.ArgumentParser(description='聚类实验室')
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1', args.port), Handler) as server:
        server.timeout = 1
        server.last_seen = time.monotonic()
        server.done = False
        url = f'http://127.0.0.1:{server.server_port}/'
        if sys.stdout:
            print(url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        # 浏览器关闭后自动退出，避免后台残留；页面也支持立即退出。
        while not server.done and time.monotonic() - server.last_seen < 180:
            server.handle_request()


if __name__ == '__main__':
    multiprocessing.freeze_support()
    main()
