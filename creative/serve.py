"""Local creative preview. Run python creative/serve.py --open."""
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import sys
import webbrowser

if __package__:
    from . import vision
else:
    import vision

ROOT = vision.ROOT
HOST = "127.0.0.1:8798"
FILES = {"/"+f.name:f for f in ROOT.iterdir() if f.suffix in (".js",".css",".html") and f.is_file()}
FILES["/"] = ROOT/"index.html"


def load_memory():
    for path in [os.getenv("TUSHIJI_MEMORY_DIR"), ROOT.parent/"memory"]:
        if path and (Path(path)/"service.py").is_file():
            spec = importlib.util.spec_from_file_location("creative_memory", Path(path)/"__init__.py")
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            from creative_memory.service import AgentService
            return AgentService


try:
    Service = load_memory()
except ImportError:
    Service = None


def memory(payload):
    # B currently supplies an in-memory implementation. Rebuild only active,
    # confirmed evidence in a request-local instance, never share between clients.
    if not Service:
        raise ValueError("当前仅使用本机记忆")
    scope, rules = payload["scope"], payload["rules"]
    if scope not in ("grid","zine") or len(rules)>len(vision.TAGS):
        raise ValueError("偏好范围无效")
    agent = Service()

    def execute(command, **fields):
        fields.update(operationId="choice-"+str(agent.revision),baseRevision=agent.revision,owner="local")
        return agent.execute(command,fields)["data"]

    enabled = {}
    for tag,sign in rules.items():
        if tag not in vision.TAGS or type(sign) is not int or sign not in (-1,1):
            raise ValueError("偏好格式无效")
        statement = ("优先" if sign>0 else "少选")+tag
        source = execute("capture",sourceType="text",rawText=scope+" "+statement)["source"]
        h = execute("learn",sourceIds=[source["sourceId"]],statement=statement,
                    scope="global",useScope="creative/"+scope,explicit=True,confirmed=True)["hypothesis"]
        if h["status"]=="enabled":
            enabled[tag] = sign
    return {"enabled":enabled}


def call(path, data):
    if path=="/api/status":
        try:
            model = vision.settings()[1]
        except ValueError:
            model = None
        return {"model":model,"memory":bool(Service)}
    if path=="/api/vision":
        images=data["images"]
        if not isinstance(images,list) or not 1<=len(images)<=3:
            raise ValueError("每次仅支持一至三张")
        return vision.analyze([base64.b64decode(x,validate=True) for x in images])
    if path=="/api/interpret":
        return vision.interpret(data["note"])
    if path=="/api/memory":
        return memory(data)
    raise ValueError("接口不存在")


class Handler(BaseHTTPRequestHandler):
    def respond(self, code, value, kind="application/json"):
        raw = value if isinstance(value,bytes) else json.dumps(value).encode()
        self.send_response(code)
        self.send_header("Content-Type",kind+"; charset=utf-8")
        self.send_header("Content-Length",str(len(raw)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Frame-Options","DENY")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        f=FILES.get(self.path.split("?")[0])
        if self.headers.get("Host")!=HOST or not f:
            return self.respond(404,{})
        self.respond(200,f.read_bytes(),{".html":"text/html",".js":"text/javascript",".css":"text/css"}[f.suffix])

    def do_POST(self):
        if (self.headers.get("Host")!=HOST or self.headers.get("Origin")!="http://"+HOST
                or self.headers.get_content_type()!="application/json"):
            return self.respond(403,{})
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=4500000:
                return self.respond(413,{"error":"数据过大"})
            payload=json.loads(self.rfile.read(size))
            value=call(self.path,payload)
        except Exception as e:
            reason=str(e) if type(e) is ValueError and not str(e)[:1].isascii() else "无法处理请求，请重试"
            return self.respond(400,{"error":reason})
        self.respond(200,value)


if __name__=="__main__":
    with ThreadingHTTPServer(("127.0.0.1",8798),Handler) as server:
        if "--open" in sys.argv:
            webbrowser.open("http://"+HOST)
        server.serve_forever()
