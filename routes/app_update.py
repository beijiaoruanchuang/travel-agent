"""Debug-build updates over the local network.

``publish`` copies an APK into ``outputs/update``; the bridge serves it. These
are the only routes a non-loopback client may reach, plus UDP discovery.
"""
import argparse
import hashlib
import json
import shutil
import socket
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "outputs" / "update"
DISCOVERY_PORT = 8788
QUESTION = b"TUSHIJI_UPDATE?"


def latest(folder=FOLDER):
    """Metadata of the published APK, or None."""
    try:
        meta = json.loads((folder / "version.json").read_text(encoding="utf-8"))
        raw = (folder / "app.apk").read_bytes()
    except (OSError, ValueError):
        return None
    return dict(meta, size=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def publish(apk, notes, folder=FOLDER):
    """Version numbers come from the Gradle metadata beside the APK."""
    apk = Path(apk)
    built = json.loads((apk.parent / "output-metadata.json").read_text(encoding="utf-8"))["elements"][0]
    old = latest(folder)
    if old and built["versionCode"] <= old["versionCode"]:
        raise ValueError("versionCode must be higher than the published one")
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(apk, folder / "app.apk")
    meta = dict(versionCode=built["versionCode"], versionName=built["versionName"], notes=notes)
    (folder / "version.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return meta


def answer_discovery(port, stop=None):
    """Tell phones which HTTP port to use; the address is the reply's sender."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", DISCOVERY_PORT))
        sock.settimeout(1)
        while not (stop and stop.is_set()):
            try:
                data, sender = sock.recvfrom(64)
                if data == QUESTION:
                    sock.sendto(b"TUSHIJI_UPDATE %d" % port, sender)
            except socket.timeout:
                continue
            except OSError:
                continue


def main():
    parser = argparse.ArgumentParser(description="Publish an APK for in-app update")
    parser.add_argument("apk", type=Path)
    parser.add_argument("--notes", default="")
    args = parser.parse_args()
    print(json.dumps(publish(args.apk, args.notes), ensure_ascii=False))


if __name__ == "__main__":
    main()
