"""Bundle the interactive map draft as a portable HTML file."""
from pathlib import Path
import argparse


def bundle():
    assets = Path(__file__).parent / "map_ui"
    html = (assets / "index.html").read_text(encoding="utf8")
    css = (assets / "map.css").read_text(encoding="utf8")
    html = html.replace('<link rel="stylesheet" href="/map.css">', f"<style>{css}</style>")
    for name in ("art.js", "map.js"):
        code = (assets / name).read_text(encoding="utf8")
        html = html.replace(f'<script src="/{name}"></script>', f"<script>{code}</script>")
    return html


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(bundle(), encoding="utf8")
