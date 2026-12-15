"""Loopback-only terminal console; native OpenSSH runs inside a local PTY."""
import hmac, os, sys, subprocess, threading, pathlib, secrets, json, base64, socket, time, webbrowser, shlex
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
ASSETS=pathlib.Path(getattr(sys,'_MEIPASS',pathlib.Path(__file__).parent))/'terminal_assets'

class Session:
 def __init__(self,args):
  self.lock=threading.Lock(); self.buffer=bytearray(); self.closed=False; self.ended=False
  if os.name=='nt':
   from winpty import PtyProcess
   self.p=PtyProcess.spawn(args,dimensions=(24,80))
  else:
   import pty, fcntl, termios, struct
   self.fd,slave=pty.openpty(); fcntl.ioctl(slave,termios.TIOCSWINSZ,struct.pack('HHHH',24,80,0,0))
   # Python subprocess uses a new session; helper opens the slave as controlling terminal.
   tty=os.ttyname(slave)
   helper='import os,sys,fcntl,termios; f=os.open(sys.argv[1],os.O_RDWR); fcntl.ioctl(f,termios.TIOCSCTTY,0); os.close(f); os.execvp(sys.argv[2],sys.argv[2:])'
   env=dict(os.environ,TERM='xterm-256color')
   try:
    interpreter='/usr/bin/python3' if getattr(sys,'frozen',False) else sys.executable
    self.p=subprocess.Popen([interpreter,'-c',helper,tty,*args],stdin=slave,stdout=slave,stderr=slave,start_new_session=True,env=env)
   finally: os.close(slave)
  threading.Thread(target=self.read,daemon=True).start()
 def read(self):
  try:
   while not self.closed:
    b=self.p.read(4096).encode('utf-8') if os.name=='nt' else os.read(self.fd,4096)
    if not b:break
    with self.lock:
     self.buffer.extend(b)
     if len(self.buffer)>4*1024*1024: del self.buffer[:-4*1024*1024]
  except (OSError,EOFError,RuntimeError):pass
  finally:self.ended=True
 def drain(self):
  with self.lock:b=bytes(self.buffer); self.buffer.clear()
  return {'data':base64.b64encode(b).decode(),'ended':self.ended or self.closed}
 def send(self,s):
  if self.closed or self.ended:raise RuntimeError('Session disconnected')
  if os.name=='nt':self.p.write(s)
  else:os.write(self.fd,s.encode('utf-8'))
 def resize(self,cols,rows):
  if self.closed or self.ended:return
  cols=max(10,min(500,int(cols))); rows=max(5,min(200,int(rows)))
  if os.name=='nt':self.p.setwinsize(rows,cols)
  else:
   import fcntl,termios,struct
   fcntl.ioctl(self.fd,termios.TIOCSWINSZ,struct.pack('HHHH',rows,cols,0,0))
 def close(self):
  if self.closed:return
  self.closed=True
  try:
   if os.name=='nt':self.p.close(force=True)
   else:
    try:self.p.terminate()
    finally:os.close(self.fd)
  except Exception:pass

class Console:
 def __init__(self,one_shot=False):
  self.one_shot=one_shot
  self.token=secrets.token_urlsafe(32); self.sessions={}; self.profiles={}; self.page=None; self.lock=threading.RLock(); owner=self
  class Handler(BaseHTTPRequestHandler):
   def log_message(self,*a):pass
   def reply(self,obj,status=200,typ='application/json'):
    b=json.dumps(obj).encode() if typ=='application/json' else obj
    self.send_response(status); self.send_header('Content-Type',typ); self.send_header('Content-Length',str(len(b))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('X-Frame-Options','DENY'); self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'"); self.end_headers(); self.wfile.write(b)
   def valid(self):return self.headers.get('Host')==f'127.0.0.1:{owner.server.server_port}' and hmac.compare_digest(self.path.split('/')[1] if self.path.startswith('/') else '',owner.token)
   def do_GET(self):
    if not self.valid():return self.reply({'error':'Forbidden'},403)
    name=urlparse(self.path).path.split('/')[-1]
    files={'':'console.html','xterm.js':'xterm.js','xterm.css':'xterm.css','fit.js':'fit.js'}
    if name not in files:return self.reply({'error':'Not found'},404)
    f=files[name]; self.reply((ASSETS/f).read_bytes(),typ='text/html' if f.endswith('html') else 'text/css' if f.endswith('css') else 'application/javascript')
   def do_POST(self):
    if not self.valid() or self.headers.get('Content-Type','').split(';')[0]!='application/json' or self.headers.get('Origin')!=f'http://127.0.0.1:{owner.server.server_port}':return self.reply({'error':'Forbidden'},403)
    try:
     length=int(self.headers.get('Content-Length','0'))
     if not 0<length<=1048576:raise ValueError('Invalid request size')
     a=json.loads(self.rfile.read(length)); action=a['action']; n=a.get('name'); result={}
     with owner.lock:
      if action=='claim':
       if not isinstance(a.get('page'),str) or not 16<=len(a['page'])<=128:raise ValueError('Invalid terminal page token')
       owner.page=a['page']
      elif owner.page is None or a.get('page')!=owner.page:raise ValueError('Another terminal window is active. Reload this page to take over.')
      elif action=='list':result={'names':list(owner.profiles),'once':owner.one_shot}
      elif action=='poll':result={k:s.drain() for k,s in owner.sessions.items() if k in owner.profiles}
      elif n not in owner.profiles:raise ValueError('Device is outside the current selection')
      elif action=='connect':
       old=owner.sessions.get(n)
       if owner.one_shot and old:
        if old.ended or old.closed:raise ValueError('Command finished. Run it again from Remote Command Manager.')
       elif not old or old.ended or old.closed:
        if old:old.close()
        owner.sessions[n]=Session(owner.profiles[n])
      elif action=='disconnect':owner.sessions[n].close()
      elif action=='input':owner.sessions[n].send(a['data'])
      elif action=='resize':owner.sessions[n].resize(a['cols'],a['rows'])
      else:raise ValueError('Unknown action')
     self.reply(result)
    except Exception as e:self.reply({'error':str(e)},400)
  self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler); self.server.daemon_threads=True
  threading.Thread(target=self.server.serve_forever,daemon=True).start()
 def open(self,profiles):
  with self.lock:
   # Keep SSH sessions alive, but scope the browser and its input to this selection.
   self.page=None
   self.profiles=dict(profiles)
  if not webbrowser.open(f'http://127.0.0.1:{self.server.server_port}/{self.token}/'):
   raise RuntimeError('Could not open the browser terminal.')
 def finished(self):
  with self.lock:
   return len(self.sessions)==len(self.profiles) and all(
    (s.closed or s.ended) and not s.buffer for s in self.sessions.values())
 def close(self):
  with self.lock:
   for s in self.sessions.values():s.close()
  self.server.shutdown(); self.server.server_close()
