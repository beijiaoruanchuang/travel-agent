"""Deterministic offline walkthrough. All places, times and transport are synthetic."""
import argparse

from .outing_chat import OutingSession, display
from .providers import instant


class DemoTransport:
    source = "fixture"

    def __init__(self):
        self.cache = {}
        self.errors = set()

    def choices(self, a, b, at, *, walking_only):
        self.cache[a, b, at] = True

        def leg(minutes, walk):
            return dict(mode="walk" if walking_only else "transit", minutes=minutes, meters=walk,
                        walkMeters=walk, transfers=0, lines=[], feeFen=None, queriedAt=at.isoformat())

        return [leg(10, 600)] if walking_only else [leg(20, 700), leg(30, 200)]


def demo_session(**options):
    discovery = dict(items={"books": dict(place="甲书店", kind="bookstore"),
                            "museum": dict(place="乙博物馆", kind="museum")},
                     reserves={}, rail=True, now=instant("2026-12-24T13:00+08:00"))
    intent = dict(day="明天", start="两点", deadline="五点", origin="出发点", destination="返程车站",
                  bookstore="must", museum="wish", prefer="none")
    return OutingSession(discovery, intent, DemoTransport(), **options)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--interactive", action="store_true")
    args = parser.parse_args()
    print("离线演示 · 地点、交通和时间均为合成数据，不代表真实行程。")
    session = demo_session()
    display(session.current())
    commands = iter(["博物馆预约14:40-15:00", "我已经逛完甲书店了，比预计晚了45分钟，现在有点累",
                     "直接返程", "确认直接返程", "15:45到达终点"])
    index = 0
    while not session.finished:
        try:
            text = input("> ") if args.interactive else next(commands)
        except (StopIteration, EOFError):
            break
        if text == "退出":
            break
        if not args.interactive:
            print("\n> " + text)
        index += 1
        try:
            display(session.edit(text, session.revision, str(index)))
        except ValueError as error:
            print("未修改 ·", error)


if __name__ == "__main__":
    main()
