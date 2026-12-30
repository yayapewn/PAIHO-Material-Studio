"""Experimental local bridge. Place next to studio.html. Use Python 3.9+.
Run python sbsar_bridge.py and choose an installed Adobe sbsrender executable.
No installation or public upload. Only open trusted, single-graph archives.
Stop with Ctrl+C. Renders default values only. Verify scale and normal orientation.
"""
import io, re, subprocess, tempfile, webbrowser, zipfile
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer

def render(engine, data):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        src=root/'input.sbsar'
        src.write_bytes(data)
        result=subprocess.run([str(engine),'render','--inputs',str(src),'--output-path',tmp,
                        '--output-name','{outputNodeName}','--output-format','png'],
                       cwd=tmp, timeout=150, check=False, stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        if result.returncode:
            log=result.stdout.decode("utf-8","replace").strip()
            raise ValueError("Adobe 運算失敗 ("+str(result.returncode)+") "+log[-320:])
        aliases={'FILM':['thinfilmweight','iridescenceweight'],'FILMTHICK':['thinfilmthickness','iridescencethickness'],'COAT':['coatweight'],'FUZZ':['fuzzweight'],'BASE':['basecolor','diffuse','base'],'ROUGH':['roughness','specularroughness','rough'],
                 'MTL':['metallic','metalness','basemetalness','mtl'],'NRM':['normal','normalgl','normaldx','nrm'],
                 'ALPHA':['opacity','alpha','geometryopacity'],'DISP':['height','displacement','disp']}
        found={}
        for p in root.glob('*.png'):
            if p.is_symlink():continue
            name=re.sub('[^a-z0-9]','',p.stem.lower())
            for k,patterns in aliases.items():
                if name in patterns or any(re.search(r'[_ .-]' + r'[_ .-]*'.join(x)+'$',p.stem.lower()) for x in patterns if len(x)>8 and not x in ('roughness','metalness')) or (not any(v in name for v in ('coat','fuzz','transmission','subsurface','thinfilm')) and any(re.search(r'[_ .-]'+x+'$',p.stem.lower()) for x in patterns)):
                    if k in found:raise ValueError('偵測到重複通道，請改用單一材質。')
                    found[k]=p
        if 'BASE' not in found:raise ValueError('未找到 BaseColor。請檢查 Designer 輸出識別碼。')
        if sum(p.stat().st_size for p in found.values())>256*1024**2:raise ValueError('請降低輸出解析度。')
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            for k,p in found.items():z.write(p,k+'.png')
        return buf.getvalue()

class Handler(BaseHTTPRequestHandler):
    def reply(self,code,body,mime='text/plain;charset=utf-8'):
        self.send_response(code)
        self.send_header('Content-Type',mime)
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.path!='/' or self.headers.get('Host')!=self.server.host:return self.reply(404,b'')
        self.reply(200,self.server.page,'text/html;charset=utf-8')
    def do_POST(self):
        if (self.path!='/render' or self.headers.get('Host')!=self.server.host or
            self.headers.get('Origin')!='http://'+self.server.host or self.headers.get('X-Studio')!='14'):
            return self.reply(403,b'')
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=256*1024**2:return self.reply(413,b'Limit: 256 MB')
            self.reply(200,render(self.server.engine,self.rfile.read(n)),'application/zip')
        except ValueError as e:self.reply(422,str(e).encode())
        except subprocess.TimeoutExpired:self.reply(504,'運算超過 150 秒。請先降低 Designer 的輸出尺寸。'.encode())
        except (OSError,subprocess.SubprocessError):self.reply(422,'Adobe 引擎運算失敗，請確認版本與授權。'.encode())

if __name__=='__main__':
    from tkinter import Tk,filedialog
    Tk().withdraw()
    path=Path(filedialog.askopenfilename(title='選擇已安裝的 Adobe sbsrender.exe'))
    if path.name.lower() not in ('sbsrender.exe','sbsrender') or not path.is_file():raise SystemExit('需要 Adobe sbsrender')
    check=subprocess.run([str(path.resolve()),'render','--help'],capture_output=True,timeout=20)
    helptext=check.stdout+check.stderr
    if not all(key in helptext for key in (b'--inputs',b'--output-path',b'--output-name',b'--output-format')):
        from tkinter.messagebox import showerror
        showerror('PAIHO','找不到必要的 Adobe render 參數，請確認 sbsrender 版本。')
        raise SystemExit(1)
    page=Path(__file__).with_name('studio.html').read_bytes()
    with HTTPServer(('127.0.0.1',0),Handler) as server:
        server.engine=path.resolve()
        server.host='127.0.0.1:'+str(server.server_port)
        server.page=page.replace(b'<meta charset',b'<meta name="engine14"><meta charset',1).replace(b'connect-src blob:',b"connect-src 'self' blob:",1)
        webbrowser.open('http://'+server.host+'/')
        server.serve_forever()
