"""Build a separate debug source tree. Never write into the client checkout."""
from pathlib import Path
import shutil
import sys

studio = Path(__file__).resolve().parents[1]
client, out = map(lambda s: Path(s).resolve(), sys.argv[1:])
if out.exists():
    raise SystemExit("Choose a new staging folder")
shutil.copytree(client / "android", out / "android", ignore=shutil.ignore_patterns("build",".gradle","local.properties"))
for src in ("test-fixtures","routes/map_ui"):
    shutil.copytree(client/src, out/src)
app = out / "android/app"
java = app / "src/main/java/com/no1/tushiji"
def change(path, before, after):
    data = path.read_text("utf8")
    if data.count(before) != 1:
        raise ValueError(f"Review changed client interface in {path}: {before}")
    path.write_text(data.replace(before,after),"utf8")

change(app/"build.gradle", "applicationIdSuffix '.dev'", "applicationIdSuffix '.zinetest'")
change(app/"src/main/AndroidManifest.xml", "</application>",
       '<activity android:name=".ZineActivity" android:exported="false" android:windowSoftInputMode="adjustResize"/>\n    </application>')
change(java/"WorkPage.java", "cover.setOnClickListener(v -> mine(a, visited));",
       "cover.setOnClickListener(v -> ZineActivity.open(a, false));")
change(java/"WorkPage.java", "Ui.CLAY, () -> mine(a, visited)", "Ui.CLAY, () -> ZineActivity.open(a, false)")
change(java/"WorkPage.java", r'later(a, "九\n宫\n格", Ui.PLUM, "九宫格")',
       r'spine(c, "九\n宫\n格", Ui.PLUM, () -> ZineActivity.open(a, true))')
change(java/"WorkPage.java", "小册排版还没有接入，这里只列已到访的经历。", "只列已到访的经历。")
change(java/"WorkPage.java", "虚线版式暂不可用。", "点私人小册翻阅与编辑，长按上方封面查看经历。")
change(java/"WorkPage.java","page.addView(cover,", "cover.setOnLongClickListener(v -> { mine(a, visited); return true; });\n        page.addView(cover,")
shutil.copy2(studio/"client/ZineActivity.java",java)
dest=app/"src/main/assets/zine"
dest.mkdir(parents=True)
for path in studio.iterdir():
    if path.suffix in {".html",".css",".js"}:
        shutil.copy2(path,dest)
