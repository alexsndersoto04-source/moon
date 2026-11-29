import fcntl, json, os, queue, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import core

WEB=Path(__file__).parent/'web'
active=set(); lock=threading.Lock(); tasks=queue.Queue()
def launch(iid):
    # One worker avoids competing investigations exhausting a mobile device.
    with lock:
        if iid in active: return
        active.add(iid)
    tasks.put(iid)

def worker():
    while True:
        iid=tasks.get()
        try: core.run(iid)
        except Exception as exc: print('Error del trabajador:',str(exc)[:300],file=sys.stderr,flush=True)
        finally:
            with lock: active.discard(iid)
            tasks.task_done()

class Handler(BaseHTTPRequestHandler):
    def allowed_host(self):
        # On the default loopback listener reject DNS rebinding hostnames.
        if self.server.server_address[0] != '127.0.0.1': return True
        try:
            host=urlsplit('http://'+self.headers.get('Host',''))
            return host.hostname in ('127.0.0.1','localhost') and host.port==self.server.server_port
        except ValueError:
            return False
    def respond(self,status,body,ctype='application/json; charset=utf-8'):
        if not isinstance(body,bytes): body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(status); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(body))); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if not self.allowed_host(): self.respond(403,{'error':'Host no permitido'}); return
        path=urlsplit(self.path).path
        if path in ('/','/app.js','/style.css'):
            file=WEB/('index.html' if path=='/' else path[1:]); self.respond(200,file.read_bytes(),{'/':'text/html; charset=utf-8','/app.js':'text/javascript; charset=utf-8','/style.css':'text/css; charset=utf-8'}[path]); return
        if path=='/api/investigations': self.respond(200,core.listing()); return
        if path=='/api/metrics': self.respond(200,core.metrics()); return
        if path.startswith('/api/investigations/'):
            try: result=core.get(int(path.split('/')[-1]))
            except ValueError: result=None
            self.respond(200 if result else 404,result or {'error':'No encontrado'}); return
        self.respond(404,{'error':'No encontrado'})
    def do_POST(self):
        if not self.allowed_host(): self.respond(403,{'error':'Host no permitido'}); return
        # Reject cross-origin browser requests. Server is for local single-user use.
        origin=self.headers.get('Origin')
        if origin and urlsplit(origin).netloc != self.headers.get('Host'): self.respond(403,{'error':'Origen no permitido'}); return
        try:
            length=int(self.headers.get('Content-Length','0'))
            if length<=0 or length>4_500_000: raise ValueError('Tamaño de solicitud inválido')
            data=json.loads(self.rfile.read(length))
            path=urlsplit(self.path).path
            if path=='/api/investigations':
                iid=core.create(data.get('problem',''),data.get('domain',''),data.get('csv',''),bool(data.get('search',False)),data.get('documents'),data.get('time_column',''),data.get('group_column','')); launch(iid); self.respond(201,{'id':iid}); return
            if path.startswith('/api/investigations/') and path.endswith('/verify'):
                iid=int(path.split('/')[-2]); result=core.verify_external(iid,data.get('csv','')); self.respond(201,result); return
            if path.startswith('/api/investigations/') and path.endswith('/resume'):
                iid=int(path.split('/')[-2]); obj=core.get(iid)
                if not obj: self.respond(404,{'error':'No encontrado'}); return
                if obj['status'] not in ('failed','interrupted','pending'): self.respond(409,{'error':'La investigación no necesita reanudarse'}); return
                launch(iid); self.respond(202,{'id':iid}); return
            self.respond(404,{'error':'No encontrado'})
        except (ValueError,TypeError,json.JSONDecodeError) as exc: self.respond(400,{'error':str(exc)})

def main():
    core.ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock_fd=os.open(core.ROOT/'server.lock',os.O_CREAT|os.O_RDWR,0o600)
    try:
        fcntl.flock(lock_fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(lock_fd)
        raise SystemExit('Ya hay un servidor usando este directorio de datos.')
    host=os.environ.get('INV_HOST','127.0.0.1'); port=int(os.environ.get('INV_PORT','8765'))
    server=ThreadingHTTPServer((host,port),Handler)
    with core.connect() as db:
        db.execute("UPDATE investigations SET status='interrupted',error='Interrumpida por cierre del servidor' WHERE status='running'")
    threading.Thread(target=worker,daemon=True).start()
    for item in core.listing():
        if item['status']=='pending': launch(item['id'])
    print(f'Investigador: http://{host}:{port}',flush=True)
    server.serve_forever()
if __name__=='__main__': main()
