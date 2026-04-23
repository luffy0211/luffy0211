"""
反向代理服务器：前端静态文件 + 后端 API
- 前端：frontend/out 静态文件
- 后端：转发 /api/* 到 localhost:8001
- uploads/outputs：转发到后端的静态文件目录
"""
import http.server
import socketserver
import urllib.request
import urllib.error
import os
from pathlib import Path

PORT = 8000
BACKEND_PORT = 8001
FRONTEND_DIR = Path(__file__).parent / "frontend" / "out"

class ProxyHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(FRONTEND_DIR), **kwargs)
    
    def do_GET(self):
        # API 请求或文件上传/输出/资源目录 -> 转发到后端
        if self.path.startswith('/api/') or self.path.startswith('/uploads/') or self.path.startswith('/outputs/') or self.path.startswith('/assets/'):
            self.proxy_to_backend()
        else:
            # 静态文件请求
            super().do_GET()
    
    def do_POST(self):
        if self.path.startswith('/api/'):
            self.proxy_to_backend()
        else:
            self.send_error(404)
    
    def do_PUT(self):
        if self.path.startswith('/api/'):
            self.proxy_to_backend()
        else:
            self.send_error(404)
    
    def do_DELETE(self):
        if self.path.startswith('/api/'):
            self.proxy_to_backend()
        else:
            self.send_error(404)
    
    def proxy_to_backend(self):
        """转发请求到后端 FastAPI"""
        try:
            content_length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(content_length) if content_length > 0 else None
            
            backend_url = f"http://localhost:{BACKEND_PORT}{self.path}"
            req = urllib.request.Request(backend_url, data=body, method=self.command)
            
            for key, value in self.headers.items():
                if key.lower() not in ['host', 'connection']:
                    req.add_header(key, value)
            
            # Increase timeout to 10 minutes for long-running tasks
            with urllib.request.urlopen(req, timeout=600) as response:
                self.send_response(response.status)
                for key, value in response.headers.items():
                    if key.lower() not in ['transfer-encoding', 'connection']:
                        self.send_header(key, value)
                self.end_headers()
                self.wfile.write(response.read())
        
        except urllib.error.HTTPError as e:
            self.send_response(e.code)
            for key, value in e.headers.items():
                if key.lower() not in ['transfer-encoding', 'connection']:
                    self.send_header(key, value)
            self.end_headers()
            self.wfile.write(e.read())
        except Exception as e:
            print(f"Proxy error: {e}")
            self.send_error(502, f"Backend error: {str(e)}")

if __name__ == "__main__":
    with socketserver.TCPServer(("", PORT), ProxyHandler) as httpd:
        print(f"Proxy server running on http://localhost:{PORT}")
        print(f"- Frontend: {FRONTEND_DIR}")
        print(f"- Backend API: http://localhost:{BACKEND_PORT}/api/*")
        print(f"- Uploads/Outputs: proxied to backend")
        httpd.serve_forever()
