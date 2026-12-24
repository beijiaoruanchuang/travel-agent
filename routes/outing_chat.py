"""In-memory pre-departure preview. Only the initial sentence goes to the model."""
import argparse
import re
import time
from copy import deepcopy
from datetime import datetime, timedelta

from .beijing_outing import outing_plan, preview, summary
from .beijing_places import nearby
from .evidence_cli import key
from .outing_intent import TAGS, extract, timing
from .outing_evidence import add_options, notes, reviewer
from .providers import instant, natural
from .transit import BEIJING, BeijingModes

PREFERENCES = {"少走路": "less_walk", "少换乘": "few_transfers", "最快到达": "fast",
               "今天有点累不想走那么多路": "less_walk", "不想走那么多路": "less_walk"}
UNDO = {"撤销", "撤销上一步", "恢复刚才的路线", "算了还是恢复刚才的路线"}


def change(text, state, catalog):
    """Parse one edit. Never apply only a recognized part of a compound message."""
    text = re.sub(r"[，,。！!\s]", "", text)
    if text in UNDO:
        return "undo"
    if text in PREFERENCES:
        state["intent"]["prefer"] = PREFERENCES[text]
        return "preference"
    shift = re.fullmatch(r"(?:高铁改签了|返程|截止时间)?(多出来|多了|推迟|延后|提前)(半小时|一小时|一个小时|[1-9]\d?分钟)", text)
    if shift:
        direction, amount = shift.groups()
        minutes = int(amount[:-2]) if amount.endswith("分钟") else 30 if amount == "半小时" else 60
        old = state["deadline"]
        new = old + timedelta(minutes=-minutes if direction == "提前" else minutes)
        if new.date() != old.date() or new <= state["start"]:
            raise ValueError("截止时间必须在出发之后且在同一天。")
        state["deadline"] = new
        state["intent"]["deadline"] = new.strftime("%H:%M")
        return "deadline"
    subject = re.fullmatch(r"(?:这个|这家)?(公园|咖啡馆?|书店|博物馆|美术馆|茶馆)?(?:我?去过了)?换(?:另?一)?[个家]", text)
    named = re.fullmatch(r"换(?:一个|一家|个|家)(公园|咖啡馆?|书店|博物馆|美术馆|茶馆)", text)
    if subject or named:
        word = (subject or named).group(1)
        visits = [v for v in state["pick"]["visits"] if not word or TAGS[v["category"]] in word]
        if len(visits) != 1:
            raise ValueError("请指定当前路线中的一站，例如“换一家书店”。")
        visit = visits[0]
        old = visit["sourceId"]
        new = next((k for k, row in catalog.items() if k not in state["active"]
                    and k not in state["excluded"] and row["kind"] == visit["category"]
                    and row["place"] != visit["place"]), None)
        if not new:
            raise ValueError("附近没有其他已核对的同类候选，保留当前路线。")
        state["excluded"].add(old)
        state["active"][state["active"].index(old)] = new
        return ("replace", old, new)
    raise ValueError("暂时只支持换同类地点、少走路、少换乘、最快到达、调整截止时间或撤销。")


class OutingSession:
    """Single-writer preview with immutable receipts and bounded map snapshot lifetime."""
    def __init__(self, discovery, intent, provider, *, clock=time.monotonic, review=None):
        self.discovery = discovery
        self.catalog = {**discovery["items"], **discovery["reserves"]}
        self.provider = provider
        self.review = review
        self.clock, self.created = clock, clock()
        self.history, self.receipts = [], {}
        self.revision = 0
        start, deadline = timing(intent, discovery["now"])
        self.state = dict(intent=deepcopy(intent), start=start, deadline=deadline,
                          active=list(discovery["items"]), excluded=set())
        self.state["pick"] = self._plan(self.state)

    def _plan(self, state):
        items = {k: self.catalog[k] for k in state["active"]}
        plan, context = outing_plan(self.discovery, items, state["start"], state["deadline"])
        pick = preview(plan, context, items, self.provider, [], [], intent=state["intent"])["suggestion"]
        if not pick:
            raise ValueError("当前候选中没有满足必去要求和截止时间的路线。")
        if self.review:
            self.review.attach(pick, items)
        return pick

    def current(self):
        pick = deepcopy(self.state["pick"])
        pick["route"]["baseRevision"] = self.revision
        return dict(revision=self.revision, status="preview_only", suggestion=pick,
                    deadline=self.state["deadline"].isoformat(), preference=self.state["intent"]["prefer"],
                    queries=len(self.provider.cache), errors=sorted(self.provider.errors))

    def edit(self, text, revision, operation_id):
        if not isinstance(operation_id, str) or not operation_id.strip():
            raise ValueError("INVALID_OPERATION_ID")
        request = (natural(revision), text)
        if operation_id in self.receipts:
            previous, response = self.receipts[operation_id]
            if request != previous:
                raise ValueError("OPERATION_ID_REUSED")
            return deepcopy(response)
        if revision != self.revision:
            raise ValueError("REVISION_CONFLICT")
        if self.clock() - self.created >= 600:
            raise ValueError("本次地图快照已超过十分钟，请重新规划。")
        draft = deepcopy(self.state)
        action = change(text, draft, self.catalog)
        if action == "undo":
            if not self.history:
                raise ValueError("没有可撤销的修改。")
            draft = self.history.pop()
        else:
            if draft == self.state:
                raise ValueError("当前已经采用这个选项。")
            if isinstance(action, tuple):
                _, old, new = action
                retained = [k for k in self.state["pick"]["route"]["order"][1:-1] if k != old]
                pinned = dict(draft["intent"])
                for k in [*retained, new]:
                    pinned[self.catalog[k]["kind"]] = "must"
                draft["pick"] = self._plan(dict(draft, intent=pinned, active=[*retained, new]))
                for visit in draft["pick"]["visits"]:
                    visit["requested"] = draft["intent"].get(visit["category"], "none")
                if new not in draft["pick"]["route"]["order"]:
                    raise ValueError("替代地点无法排入当前行程，保留原路线。")
            else:
                draft["pick"] = self._plan(draft)
            self.history.append(self.state)
        previous = self.state["pick"]
        self.state = draft
        self.revision += 1
        output = self.current()
        current = output["suggestion"]
        output["change"] = dict(
            walkMeters=current["walkMeters"] - previous["walkMeters"],
            arrivalMinutes=int((instant(current["arrival"]) - instant(previous["arrival"])).total_seconds() / 60),
            slackMinutes=current["route"]["slack"] - previous["route"]["slack"])
        self.receipts[operation_id] = request, deepcopy(output)
        return output


def display(output):
    pick = output["suggestion"]
    fare = "票价待核实" if pick["fareFen"] is None else f"交通费约 {pick['fareFen']/100:g} 元"
    print(f"第 {output['revision'] + 1} 版 · " + " → ".join(pick["names"]))
    if "change" in output:
        delta = output["change"]
        parts = []
        for field, more, less, unit in (("walkMeters", "多走", "少走", "米"),
                                        ("arrivalMinutes", "晚到", "早到", "分钟"),
                                        ("slackMinutes", "余量增加", "余量减少", "分钟")):
            value = delta[field]
            if value:
                parts.append(f"{more if value > 0 else less} {abs(value)} {unit}")
        print("相比上一版 · " + ("，".join(parts) or "步行距离、到达时间和余量不变"))
    print(f"预计 {pick['arrival'][11:16]} 抵达，截止 {output['deadline'][11:16]}，"
          f"扣除缓冲余 {pick['route']['slack']} 分钟，步行 {pick['walkMeters']} 米，{fare}。")
    for leg in pick["route"]["legs"]:
        for line in leg["lines"]:
            print(f"  {line['line']} · {line['board']} → {line['alight']}")
    if not pick["visits"]:
        print("未排入中途体验，本版只预览直接返程。")
    for line in notes(pick):
        print(line)
    if output["errors"]:
        print("部分交通候选不可用。")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", required=True, help="Initial public outing request sent to SiliconFlow")
    parser.add_argument("--follow", action="append", help="Replay one local edit. Repeat for multiple turns.")
    add_options(parser)
    args = parser.parse_args()
    model_key = key("SILICONFLOW_API_KEY")
    intent = extract(args.request, model_key)
    review = reviewer(args, parser, model_key)
    timing(intent, datetime.now(BEIJING))
    token = key("AMAP_WEB_KEY")
    if not token:
        raise ValueError("missing key")
    discovery = nearby(intent, token)
    if "reason" in discovery:
        raise ValueError(summary(discovery))
    points = dict(discovery["anchors"])
    for group in ("items", "reserves"):
        points.update({k: row["point"] for k, row in discovery[group].items()})
    session = OutingSession(discovery, intent, BeijingModes(points, token, limit=32), review=review)
    print(f"出发前预览 · {session.state['start']:%Y-%m-%d %H:%M} 出发，每站模拟停留 20 分钟，"
          f"假设无排队，预留 {30 if discovery['rail'] else 10} 分钟。营业与入口待核实。")
    display(session.current())
    turns = iter(args.follow) if args.follow else None
    index = 0
    while True:
        try:
            text = next(turns) if turns else input("修改行程（输入退出结束）> ")
        except (StopIteration, EOFError):
            break
        if text.strip() in ("退出", "结束"):
            break
        index += 1
        try:
            display(session.edit(text, session.revision, str(index)))
        except ValueError as exc:
            print(f"未修改 · {exc}")


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
