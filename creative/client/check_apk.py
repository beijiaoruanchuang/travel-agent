from pathlib import Path
import re
import sys
import zipfile

root = Path(__file__).resolve().parents[2]
apk = Path(sys.argv[1]) if len(sys.argv)>1 else root/"android/app/build/outputs/apk/debug/app-debug.apk"
def normalized(raw):
    return raw.replace(b"\r\n", b"\n")


with zipfile.ZipFile(apk) as bundle:
    assets = {name for name in bundle.namelist() if name.startswith("assets/zine/")}
    editor = root/"creative"
    expected = {"index.html", *re.findall(r'(?:src|href)="([a-z]+[.](?:js|css))"', (editor/"index.html").read_text("utf8"))}
    assert assets == {"assets/zine/"+name for name in expected}, assets
    for name in expected:
        assert normalized(bundle.read("assets/zine/"+name)) == normalized((editor/name).read_bytes()), name
    for name in ["index.html","map.js","map.css"]:
        assert normalized(bundle.read("assets/"+name)) == normalized((root/"routes/map_ui"/name).read_bytes()), name
    dex = b"".join(bundle.read(name) for name in bundle.namelist() if name.endswith(".dex"))
    for activity in ["MainActivity","WorkPage","ZineActivity","InboxStore","PrivacyFilter"]:
        assert ("Lcom/no1/tushiji/"+activity+";").encode() in dex, activity
    assert "com.no1.tushiji.ZineActivity".encode("utf-16le") in bundle.read("AndroidManifest.xml")
print("Main client, map, editor assets, registration and bridge present")
