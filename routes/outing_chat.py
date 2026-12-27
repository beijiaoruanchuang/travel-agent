"""In-memory outing and progress session with opt-in follow-up interpretation."""
import argparse
import json
import re
import time
from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path

from .beijing_outing import outing_plan, preview, summary
from .beijing_places import nearby, resolve
from .place_search import SearchError
from .opinions import redact
from .route_risks import forecast
from .evidence_cli import key
from .outing_intent import TAGS, extract, timing
from .outing_evidence import add_options, attach_tips, notes, reviewer, web_notes
from .outing_memory import FileMemory
from .outing_windows import apply_window, visit_details, visit_edit
from .outing_progress import advance, direct_return, progress_command
from .route_view import change_card, map_view
from .outing_semantics import interpret
from .public_reviews import public_reviews, fusion
from .experience_graph import GRAPH
from .personalized import _resolve
from .providers import instant, natural
from .transit import BEIJING, BeijingModes

PREFERENCES = {"少走路": "less_walk", "少换乘": "few_transfers", "最快到达": "fast",
               "今天有点累不想走那么多路": "less_walk", "不想走那么多路": "less_walk"}
UNDO = {"撤销", "撤销上一步", "恢复刚才的路线", "算了还是恢复刚才的路线"}


def change(text, state, catalog):
    """Apply a complete turn to a private draft. Reject incomplete or conflicting edits."""
    parts = [p.strip() for p in re.split(r"[，,；;]|然后|同时", text) if p.strip()]
    if not 1 <= len(parts) <= 4:
        raise ValueError("请简化这次修改。")
    try:
        return single_change(text, state, catalog)
    except ValueError:
        if len(parts) == 1:
            raise
    actions = set()
    for part in parts:
        action = single_change(part, state, catalog)
        if action == "undo" or isinstance(action, tuple) or action in actions:
            raise ValueError("请单独换地点或撤销，同一项只修改一次。")
        actions.add(action)
    return "combined"


def single_change(text, state, catalog):
    """Parse one edit. Never apply only a recognized part of a compound message."""
    text = re.sub(r"[，,。！!\s]", "", text)
    if text in UNDO:
        return "undo"
    timing_edit = visit_edit(text, state)
    if timing_edit:
        return timing_edit
    if text in PREFERENCES:
        state["intent"]["prefer"] = PREFERENCES[text]
        return "preference"
    if text in ("按我的偏好", "恢复我的偏好"):
        state["intent"]["prefer"] = "none"
        return "preference"
    groups = {"朋友也来": "friends", "朋友突然要来": "friends", "和朋友一起": "friends",
              "和父母一起": "parents", "一个人去": "solo", "自己去": "solo"}
    if text in groups:
        state["companions"] = groups[text]
        return "companions"
    limit = re.fullmatch(r"(?:步行|走路)(?:最多|不超过)([1-9]\d{0,4})米", text)
    if limit:
        state["maxWalk"] = int(limit[1])
        return "walk_limit"
    if text == "取消步行上限":
        state["maxWalk"] = None
        return "walk_limit"
    skip = re.fullmatch(r"(?:不去|跳过|去掉)(公园|咖啡馆?|书店|博物馆|美术馆|茶馆)了?", text)
    if skip:
        kind = next(k for k, word in TAGS.items() if word in skip[1])
        if state["intent"].get(kind) == "must":
            raise ValueError("该站已列为必去，请先解除必去要求。")
        if not any(catalog[k]["kind"] == kind for k in state["active"]):
            raise ValueError("本次行程没有这类候选。")
        state["intent"][kind] = "avoid"
        return "category:" + kind
    release = re.fullmatch(r"(公园|咖啡馆?|书店|博物馆|美术馆|茶馆)(?:改为可选|不用必去)", text)
    if release:
        kind = next(k for k, word in TAGS.items() if word in release[1])
        if state["intent"].get(kind) != "must":
            raise ValueError("该类别没有必去要求。")
        state["intent"][kind] = "wish"
        return "category:" + kind
    visit = re.fullmatch(r"(公园|咖啡馆?|书店|博物馆|美术馆|茶馆)?(?:停留|待|逛)([1-9]\d{0,2})分钟", text)
    if visit:
        matching = [v for v in state["pick"]["visits"]
                    if not visit[1] or TAGS.get(v["category"], "地点") in visit[1]]
        if len(matching) != 1:
            raise ValueError("请指明哪一站要调整停留时长。")
        category = matching[0]["category"]
        state["stays"][category] = int(visit[2])
        return "stay:" + category
    absolute = re.fullmatch(r"(?:最晚|截止时间|返程)(?:改到|改成|改为)?(1[2-9]|2[0-3])[:：]([0-5]\d)(?:前到站)?", text)
    if absolute:
        deadline = state["deadline"].replace(hour=int(absolute[1]), minute=int(absolute[2]))
        if deadline <= state["start"]:
            raise ValueError("截止时间必须在出发之后。")
        state["deadline"] = deadline
        state["intent"]["deadline"] = deadline.strftime("%H:%M")
        return "deadline"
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
        visits = [v for v in state["pick"]["visits"] if not word or TAGS.get(v["category"], "地点") in word]
        if len(visits) != 1:
            raise ValueError("请指定当前路线中的一站，例如“换一家书店”。")
        visit = visits[0]
        old = visit["sourceId"]
        new = next((k for k, row in catalog.items() if k in state["pool"] and k not in state["active"]
                    and k not in state["excluded"] and row["kind"] == visit["category"]
                    and row["place"] != visit["place"]), None)
        if not new:
            raise ValueError("附近没有其他已核对的同类候选，保留当前路线。")
        state["excluded"].add(old)
        state["active"][state["active"].index(old)] = new
        return ("replace", old, new)
    raise ValueError("没能完整识别修改。可以试试“和朋友一起，少换乘”或“博物馆停留60分钟”。")


class NoRoute(ValueError):
    pass


class OutingSession:
    """Single-writer preview with immutable receipts and bounded map snapshot lifetime."""
    def __init__(self, discovery, intent, provider, *, clock=time.monotonic, review=None,
                 memory=None, contributions=None, locate=None, follow_model=None, restored=None, recall_index=None):
        self.recall_index = recall_index
        self.persist = None
        self.discovery = discovery
        self.catalog = {**discovery["items"], **discovery["reserves"]}
        self.provider = provider
        self.locate = locate
        self.follow_model = follow_model
        self.proposal = None
        self.search_count = 0
        self.pending = None
        self.finished = None
        self.review = review
        self.memory = memory
        self.snapshot = memory.read() if memory else None
        if recall_index and self.snapshot and recall_index.scope != (self.snapshot.owner, self.snapshot.trip_id):
            raise ValueError("MEMORY_SCOPE_MISMATCH")
        self.contributions = contributions
        self.clock, self.created = clock, clock()
        self.history, self.receipts = [], {}
        self.revision = 0
        start, deadline = ((restored["start"], restored["deadline"]) if restored
                           else timing(intent, discovery["now"]))
        self.state = dict(intent=deepcopy(intent), start=start, deadline=deadline,
                          bookings={}, hours={}, queues={}, progress=[], pinned=set(),
                          companions="solo", maxWalk=None, stays={}, sequence=(),
                          active=list(discovery["items"]), excluded=set(), pool=set(self.catalog))
        if restored:
            self.state.update(restored)
        self.state["pick"] = self._remaining(self.state, self.snapshot)

    def _plan(self, state, snapshot=None, *, repair=False, compare=True):
        snapshot = snapshot or self.snapshot
        items = {k: self.catalog[k] for k in state["active"]}
        plan, context = outing_plan(self.discovery, items, state["start"], state["deadline"])
        if state["progress"]:
            ids = [p["sourceId"] for p in state["progress"]]
            context["previous"] = [v["sourceId"] for v in state.get("pick", {}).get("visits", [])
                                   if v["sourceId"] in items]
            plan["completed"] = ids[:-1]
            plan["stops"].extend(dict(stopId=pid) for pid in plan["completed"])
            context["originId"] = plan["stops"][0]["stopId"] = ids[-1]
        context.update(companions=state["companions"], maxWalk=state["maxWalk"],
                       sequence=state.get("confirmOrder", state["sequence"]),
                       repair=repair, retain=set(state.get("retain", ())) | state["bookings"].keys())
        for stop in plan["stops"]:
            if stop["stopId"] in items:
                kind = items[stop["stopId"]]["kind"]
                stop["stay"] = state["stays"].get(kind, stop["stay"])
                apply_window(stop, state)
        hypotheses, bindings = (), ()
        if snapshot:
            plan.update(owner=snapshot.owner, tripId=snapshot.trip_id)
            context.update(owner=snapshot.owner, tripId=snapshot.trip_id)
            hypotheses, bindings = snapshot.hypotheses, snapshot.bindings
        if compare and (snapshot or self.recall_index) and not repair and not context["sequence"]:
            saved = self._saved(state)
            features = _resolve(plan, context, hypotheses, bindings)
            for old, item in items.items():
                if old in context["retain"] or old in state["pinned"] or old in state["queues"] or old in state["hours"]:
                    continue
                primary = next((k for k, v in self.discovery["items"].items() if v["kind"] == item["kind"]), None)
                if not primary:
                    continue
                def score(k):
                    edges = GRAPH.lookup(self.catalog[k], state["start"].date())["evidence"]
                    return (k in saved, sum(e["feature"] in features for e in edges), k == primary)
                eligible = [k for k in self.catalog if k in state["pool"] and k not in state["excluded"]
                            and self.catalog[k]["kind"] == item["kind"]]
                best = max(eligible, key=score, default=old)
                if best == old:
                    continue
                variant = dict(state, active=[best if k == old else k for k in state["active"]])
                try:
                    choice = self._plan(variant, snapshot, compare=False)
                except NoRoute:
                    continue
                if best in choice["route"]["order"] and all(
                        state["intent"].get(v["kind"]) != "wish" or v["kind"] in
                        {s["category"] for s in choice["visits"]} for v in items.values()):
                    state["active"] = variant["active"]
                    if self.review:
                        self.review.attach(choice, {k: self.catalog[k] for k in state["active"]})
                    return choice
        result = preview(plan, context, items, self.provider, hypotheses, bindings,
                         intent=state["intent"])
        pick = result["suggestion"]
        if not pick:
            reasons = {reason for trial in result["trials"] for reason in trial["rejected"]}
            if reasons.intersection({"appointment", "closing"}):
                raise NoRoute("候选路线存在入场或闭馆时间冲突，请核对预约、排队和停留时长。")
            raise NoRoute("未找到可行路线，请检查步行上限、必去站、停留时长和截止时间。")
        for visit, stage in zip(pick["visits"], pick["route"]["timeline"]):
            visit_details(visit, items[visit["sourceId"]], state, stage)
        pick["route"]["risk"] = forecast(pick["route"], plan["stops"])
        if self.review and not repair and compare:
            self.review.attach(pick, items)
        if self.memory and self.memory.read() != snapshot:
            raise ValueError("MEMORY_CHANGED")
        return pick

    def _remaining(self, state, snapshot):
        try:
            return self._plan(state, snapshot)
        except NoRoute as exc:
            if not state["progress"]:
                raise
            # Keep the reported departure even if no safe onward plan is available.
            origin = state["progress"][-1]["sourceId"]
            legs = self.provider.choices(origin, "station", state["start"], walking_only=False)
            if state["maxWalk"] is not None:
                legs = [leg for leg in legs if leg["walkMeters"] <= state["maxWalk"]]
            direct = None
            if legs:
                buffer = 30 if self.discovery.get("rail", True) else 10
                timely = [leg for leg in legs if state["start"] + timedelta(
                    minutes=leg["minutes"] + buffer) <= state["deadline"]]
                priority = {"less_walk": "walkMeters", "few_transfers": "transfers"}.get(
                    state["intent"].get("prefer"), "minutes") if timely else "minutes"
                leg = min(timely or legs, key=lambda x: (x[priority], x["minutes"], x["walkMeters"]))
                arrival = state["start"] + timedelta(minutes=leg["minutes"])
                direct = dict(arrival=arrival.isoformat(), walkMeters=leg["walkMeters"],
                              slack=int((state["deadline"] - arrival).total_seconds() // 60) - buffer)
            visits = [dict(sourceId=k, place=self.catalog[k]["place"], category=self.catalog[k]["kind"])
                      for k in state["active"] if state["intent"].get(self.catalog[k]["kind"]) != "avoid"]
            expired = [f"{self.catalog[k]['place']}最晚入场 {end:%H:%M}，离站时已超时"
                       for k, (_, end) in state["bookings"].items() if end < state["start"]]
            return dict(blocked="、".join(expired) or str(exc), visits=visits, direct=direct)

    def _refresh(self):
        if self.clock() >= self.created + 600:
            raise ValueError("本次地图快照已超过十分钟，请重新规划。")
        if not self.memory:
            return
        latest = self.memory.read()
        if latest == self.snapshot:
            return
        if (latest.owner, latest.trip_id) != (self.snapshot.owner, self.snapshot.trip_id):
            raise ValueError("MEMORY_SCOPE_MISMATCH")
        if (latest.hypotheses, latest.bindings) == (self.snapshot.hypotheses, self.snapshot.bindings):
            self.snapshot = latest
            return
        self.state["pick"] = self._remaining(self.state, latest)
        self.snapshot = latest
        self.proposal = None
        self.pending = None
        self.revision += 1
        self.receipts.clear()
        for prior in self.history:
            prior.pop("pick", None)

    def _saved(self, state):
        return self.recall_index.match(self.catalog, state["start"].isoformat(), state["companions"]) if self.recall_index else {}

    def at_stop(self, pid, at, *, dismiss=None):
        if not self.recall_index or self.finished or pid not in {v["sourceId"] for v in self.state["pick"]["visits"]}:
            return None
        matches = self.recall_index.match({pid: self.catalog[pid]}, at, self.state["companions"])
        tip = matches.get(pid)
        if dismiss and tip and tip["savedId"] == dismiss:
            self.recall_index.dismissed.add(dismiss)
            return None
        return tip

    def _present(self, output):
        result = deepcopy(output)
        if result["suggestion"]:
            pick = result["suggestion"]
            points = self.discovery.get("anchors", {})
            stops = [dict(stopId=k, place=n, point=self.catalog.get(k, {}).get("point") or points.get(k),
                          locked=k in self.state["bookings"] or
                          self.state["intent"].get(self.catalog.get(k, {}).get("kind")) == "must")
                     for k, n in zip(pick["route"]["order"], pick["names"])]
            pick["map"] = map_view(pick["route"], stops)
            attach_tips(result["suggestion"], self.contributions, datetime.now(BEIJING).date())
            if self.recall_index:
                matches = self._saved(self.state)
                pick["savedStops"] = [v["sourceId"] for v in pick["visits"] if v["sourceId"] in matches]
            for visit in result["suggestion"]["visits"]:
                visit["reviews"] = public_reviews(self.catalog[visit["sourceId"]], datetime.now(BEIJING).date())
                visit["sources"] = fusion(visit)
        return result

    def current(self):
        if self.finished:
            return deepcopy(self.finished)
        self._refresh()
        return self._present(self._output())

    def _output(self):
        pick = deepcopy(self.state["pick"])
        blocked = pick.get("blocked")
        if not blocked:
            pick["route"]["baseRevision"] = self.revision
        return dict(revision=self.revision, status="blocked" if blocked else "preview_only",
                    progress=deepcopy(self.state["progress"]), blocked=blocked, direct=pick.get("direct"),
                    pendingStops=[v["place"] for v in pick["visits"]] if blocked else [],
                    suggestion=None if blocked else pick,
                    deadline=self.state["deadline"].isoformat(), preference=self.state["intent"]["prefer"],
                    companions=self.state["companions"], maxWalk=self.state["maxWalk"],
                    memoryRevision=self.snapshot.revision if self.snapshot else None,
                    queries=len(self.provider.cache), errors=sorted(self.provider.errors))

    def _experience_candidates(self, draft, name, feature, day, options):
        yield from list(self.catalog.items())
        if options or not self.locate:
            return
        searches = 0
        for public_name in GRAPH.places_for(feature, day):
            if self.search_count >= 6 or searches >= 2:
                break
            if public_name == name:
                continue
            searches += 1
            self.search_count += 1
            try:
                item = self.locate(public_name)
            except SearchError:
                continue
            if "reason" in item or item["id"] in self.discovery.get("endpointIds", ()):
                continue
            pid = "poi-" + item["id"]
            if pid in draft["pool"] or not any(e["feature"] == feature
                    for e in GRAPH.lookup(item, day)["evidence"]):
                continue
            self.provider.add_point(pid, item["point"])
            self.catalog[pid] = dict(item, providerId=item["id"])
            draft["pool"].add(pid)
            yield pid, self.catalog[pid]

    def _substitute(self, draft, name, feature):
        visits = draft["pick"]["visits"]
        matches = [v for v in visits if v["place"] == name]
        if len(matches) != 1:
            raise ValueError("请指定要替换的行程地点全名。")
        old, kind = matches[0]["sourceId"], matches[0]["category"]
        if old in draft["bookings"] or old in draft["pinned"] or draft["intent"].get(kind) == "must":
            raise ValueError("该站已锁定，请先核对预约或必去要求。")
        day = draft["start"].date()
        retained = [v["sourceId"] for v in visits if v["sourceId"] != old]
        excluded = set(draft["active"]) | draft["excluded"] | {v["sourceId"] for v in draft["progress"]}
        options = []
        for pid, item in self._experience_candidates(draft, name, feature, day, options):
            if pid in excluded or pid not in draft["pool"] or item["place"] == name:
                continue
            new_kind = item["kind"]
            if draft["intent"].get(new_kind) == "avoid" or any(
                    self.catalog[k]["kind"] == new_kind for k in draft["active"] if k != old):
                continue
            edges = GRAPH.lookup(item, day)
            evidence = next((e for e in edges["evidence"] if e["feature"] == feature), None)
            if not evidence or edges["hold"]:
                continue
            probe = deepcopy(draft)
            probe["active"] = [pid if k == old else k for k in draft["active"]]
            probe["sequence"] = tuple(pid if k == old else k for k in draft["sequence"])
            probe["excluded"].add(old)
            probe["pinned"].add(pid)
            if kind in probe["stays"] and new_kind != kind:
                probe["stays"][new_kind] = probe["stays"].pop(kind)
            if new_kind != kind:
                probe["intent"][kind] = "none"
                probe["intent"][new_kind] = "wish"
            probe["retain"] = {*retained, pid}
            try:
                pick = self._plan(probe, compare=False)
            except NoRoute:
                continue
            rank = (pick["route"]["risk"]["critical"]["delayCapacity"] < 10,
                    pick["walkMeters"] if draft["intent"]["prefer"] == "less_walk" else -pick["route"]["slack"],
                    pick["walkMeters"])
            options.append((rank, probe, evidence, pid))
            if len(options) >= 3:
                break
        if not options:
            raise ValueError("没有找到有体验依据且能按时到达的替代地，保留原方案。")
        _, probe, edge, pid = min(options, key=lambda o: o[0])
        draft.update(probe)
        return ("experience", old, pid, edge)

    def _change(self, text, draft):
        swap_goal = re.fullmatch(r"(.+?)不去了[，,]?(?:(?:还是|还)?想(看古建筑|看书画|看钱币|慢跑|看题字|拍合照)|合照还想拍)[。！]?", text)
        if swap_goal:
            goals = {"看古建筑": "architecture", "看书画": "painting", "看钱币": "coin_history",
                     "慢跑": "jogging", "看题字": "lettering", "拍合照": "photos"}
            return self._substitute(draft, swap_goal[1], goals[swap_goal[2] or "拍合照"])
        if text in ("直接返程", "确认直接返程"):
            direct_return(draft, text == "确认直接返程")
            return "return"
        for visit in draft["pick"]["visits"]:
            name, kind = visit["place"], visit["category"]
            if text in (f"移除{name}", f"{name}改为可选"):
                if sum(v["place"] == name for v in draft["pick"]["visits"]) != 1:
                    raise ValueError("需要先确认同名地点。")
                if text == f"{name}改为可选":
                    draft["intent"][kind] = "wish"
                    return "release"
                if draft["intent"].get(kind) == "must":
                    raise ValueError(f"请先输入“{name}改为可选”解除必去要求。")
                draft["intent"][kind] = "avoid"
                draft["active"].remove(visit["sourceId"])
                draft["sequence"] = tuple(k for k in draft["sequence"] if k != visit["sourceId"])
                draft["stays"].pop(kind, None)
                return "remove"
            if text.startswith(name) and re.fullmatch(r"停留[1-9]\d{0,2}分钟", text[len(name):]):
                if sum(v["place"] == name for v in draft["pick"]["visits"]) != 1:
                    raise ValueError("需要先确认同名地点。")
                draft["stays"][kind] = int(text[len(name) + 2:-2])
                return "stay:" + kind
        if text == "恢复自动排序":
            draft["sequence"] = ()
            return "sequence"
        if text.startswith("先去") and "再去" in text:
            names = re.split(r"[，,]?再去", text[2:])
            visits = draft["pick"]["visits"]
            by_name = {v["place"]: v["sourceId"] for v in visits}
            if len(names) != len(visits) or len(set(names)) != len(names) or set(names) != set(by_name):
                raise ValueError("请按顺序列出当前所有中途站的完整名称。")
            draft["sequence"] = tuple(by_name[n] for n in names)
            return "sequence"
        add = re.fullmatch(r"(?:加入|再去|加一站)[：:]?(.+)", text)
        swap = re.fullmatch(r"把(.+?)换成(.+)", text)
        if not add and not swap:
            action = change(text, draft, self.catalog)
            draft["sequence"] = tuple(k for k in draft["sequence"]
                                      if draft["intent"].get(self.catalog[k]["kind"]) != "avoid")
            if isinstance(action, tuple) and draft["sequence"]:
                _, old, new = action
                draft["sequence"] = tuple(new if k == old else k for k in draft["sequence"])
            return action
        visits = draft["pick"]["visits"]
        old = None
        if swap:
            matches = [v["sourceId"] for v in visits if v["place"] == swap[1]]
            if len(matches) != 1:
                raise ValueError("请指定当前路线中要替换的完整地点名。")
            old = matches[0]
            if old in draft["bookings"]:
                raise ValueError("该站有预约，请先解除预约限制。")
        name = (add[1] if add else swap[2]).strip()
        if (not re.fullmatch(r"[\w·（）() -]{2,40}", name) or redact(name) != name
                or re.search(r"我家|住址|家里|宿舍|公司$|\d+室|\d{6}|然后|再去|同时|必须|不要", name)):
            raise ValueError("请单独输入公开地点名。")
        if not self.locate or self.search_count >= 6:
            raise ValueError("本次会话无法继续检索新地点。")
        self.search_count += 1
        try:
            row = self.locate(name)
        except SearchError:
            raise ValueError("地点检索暂不可用。") from None
        if row.get("reason") == "ambiguous":
            raise ValueError(summary(row))
        if "reason" in row or not row.get("place") or re.search("暂停营业|已关闭|不对外开放|停业装修", row["place"]):
            raise ValueError("未确认该地点，请核对地图全名。")
        pid, kind = "poi-" + row["id"], row["kind"]
        if any(p["sourceId"] == pid for p in draft["progress"]):
            raise ValueError("该站已完成，不重复加入。")
        active = [k for k in draft["active"] if draft["intent"].get(self.catalog[k]["kind"]) != "avoid"]
        if row["id"] in self.discovery.get("endpointIds", ()) or pid in active:
            raise ValueError("地点已在行程候选中。")
        if old and kind != self.catalog[old]["kind"]:
            raise ValueError("请替换为同类地点，保留原类别要求。")
        if old:
            active.remove(old)
            draft["excluded"].add(old)
        if len(active) >= 3 or any(self.catalog[k]["kind"] == kind for k in active):
            raise ValueError("最多三站，每类一站。请用“把原地点换成新地点”。")
        self.provider.add_point(pid, row["point"])
        self.catalog.setdefault(pid, dict(row, providerId=row["id"]))
        draft["pool"].add(pid)
        draft["pinned"].add(pid)
        draft["retain"] = {v["sourceId"] for v in visits if v["sourceId"] != old}
        draft["active"] = [*active, pid]
        draft["intent"][kind] = "must"
        if draft["sequence"]:
            draft["sequence"] = (tuple(pid if k == old else k for k in draft["sequence"])
                                 if old else (*draft["sequence"], pid))
        return "named"

    def _keep_stops(self, prior, current):
        """Try small changes in increasing minutes. Never shorten an appointment or a fixed stay."""
        wanted = [v["sourceId"] for v in prior.get("visits", []) if v["sourceId"] in self.state["active"]]
        if not wanted or current and set(wanted).issubset(current["route"]["order"]):
            return None
        for cut in (5, 10):
            options = []
            for pid in wanted:
                item = self.catalog[pid]
                kind = item["kind"]
                if pid in self.state["bookings"] or kind in self.state["stays"] or self.state["intent"].get(kind) == "must":
                    continue
                probe = deepcopy(self.state)
                probe.update(retain=set(wanted))
                probe["stays"][kind] = 20 - cut
                try:
                    result = self._plan(probe, repair=True)
                except NoRoute:
                    continue
                options.append((result["route"]["slack"], -result["walkMeters"], pid, probe, result))
            if options:
                slack, _, pid, probe, result = max(options, key=lambda row: row[:3])
                probe["confirmOrder"] = tuple(result["route"]["order"][1:-1])
                self.pending = probe
                return dict(place=self.catalog[pid]["place"], stay=20-cut, savedMinutes=cut,
                            names=result["names"], slack=slack, walkMeters=result["walkMeters"])
        return None

    def _suggest(self, draft):
        # Relax only one constraint per trial. Never apply the probe to the live state.
        for field in ("maxWalk", "deadline"):
            if field == "maxWalk" and draft[field] is None:
                continue
            probe = deepcopy(draft)
            if field == "deadline":
                probe[field] = draft[field].replace(hour=23, minute=59)
                probe["intent"]["prefer"] = "fast"
            else:
                probe[field] = None
                probe["intent"]["prefer"] = "less_walk"
            try:
                pick = self._plan(probe, repair=True)
            except NoRoute:
                continue
            candidate = deepcopy(draft)
            if field == "deadline":
                limit = probe[field] - timedelta(minutes=pick["route"]["slack"])
                if limit <= draft[field]:
                    continue
                candidate[field] = limit
                candidate["intent"]["deadline"] = limit.strftime("%H:%M")
                extra = int((limit - draft[field]).total_seconds() / 60)
                hint = f"截止时间推迟 {extra} 分钟至 {limit:%H:%M}，扣除缓冲后无余量"
                if self.discovery.get("rail", True):
                    hint += "，请先核对车次，车票不会自动改签"
            else:
                if pick["walkMeters"] <= draft[field]:
                    continue
                candidate[field] = pick["walkMeters"]
                hint = f"步行上限放宽到 {candidate[field]} 米"
            candidate["confirmOrder"] = tuple(pick["route"]["order"][1:-1])
            self.pending = candidate
            raise ValueError(f"当前候选未找到可行路线。可将{hint}，预计经过{' → '.join(pick['names'])}。输入“接受建议”重算。")

    def edit(self, text, revision, operation_id, *, order=None):
        if order is not None and (text or not isinstance(order, list) or
                                  not all(isinstance(k, str) for k in order)):
            raise ValueError("INVALID_ORDER")
        progress = progress_command(text)
        arrived = re.fullmatch(r"([01]?\d|2[0-3])[:：]([0-5]\d)到达终点", text)
        retry = text == "重新规划"
        if not isinstance(operation_id, str) or not operation_id.strip():
            raise ValueError("INVALID_OPERATION_ID")
        if not self.finished and (operation_id in self.receipts or not (progress or arrived or retry)):
            self._refresh()
        request = (natural(revision), text if order is None else tuple(order))
        if operation_id in self.receipts:
            previous, response = self.receipts[operation_id]
            if request != previous:
                raise ValueError("OPERATION_ID_REUSED")
            return deepcopy(response) if self.finished else self._present(response)
        if self.finished:
            raise ValueError("本次行程已结束。")
        if revision != self.revision:
            raise ValueError("REVISION_CONFLICT")
        if arrived:
            at = self.state["start"].replace(hour=int(arrived[1]), minute=int(arrived[2]))
            if at <= self.state["start"]:
                raise ValueError("抵达时间必须晚于离开时间。")
            if self.persist:
                self.persist(operation_id, dict(arrival=at.isoformat()), self.state)
            self.revision += 1
            self.finished = dict(status="finished", revision=self.revision, suggestion=None,
                                 progress=deepcopy(self.state["progress"]), arrival=at.isoformat(),
                                 destination=self.state["intent"].get("destination", "北京南站"))
            self.history.clear()
            self.pending = None
            self.receipts = {operation_id: (request, self.finished)}
            return deepcopy(self.finished)
        draft = deepcopy(self.state)
        proposal, self.proposal = self.proposal, None
        if text == "确认修改":
            if not proposal:
                raise ValueError("当前没有待确认的语义修改。")
            text = proposal
        pending, self.pending = self.pending, None
        if progress or retry:
            if progress:
                advance(draft, progress)
            latest = self.memory.read() if self.memory else None
            if latest and (latest.owner, latest.trip_id) != (self.snapshot.owner, self.snapshot.trip_id):
                raise ValueError("MEMORY_SCOPE_MISMATCH")
            self.provider.cache.clear()
            self.provider.errors.clear()
            draft["pick"] = self._remaining(draft, latest)
            if progress and self.persist:
                self.persist(operation_id, draft["progress"][-1], draft)
            self.created = self.clock()
            self.snapshot = latest
            self.history.clear()
            self.receipts.clear()
            action = "progress" if progress else "retry"
        elif order is not None:
            visits = draft["pick"]["visits"]
            if len(order) < 2 or sorted(order) != sorted(v["sourceId"] for v in visits):
                raise ValueError("INVALID_ORDER")
            draft["sequence"] = tuple(order)
            action = "sequence"
        elif text == "接受建议":
            if pending is None:
                raise ValueError("当前没有待确认的建议。")
            draft, action = pending, "combined"
        else:
            try:
                action = self._change(text, draft)
            except ValueError as exc:
                if not self.follow_model or not str(exc).startswith("没能完整识别"):
                    raise
                normalized = interpret(text, self.state["pick"], self.follow_model)
                self._change(normalized, deepcopy(self.state))
                self.proposal = normalized
                raise ValueError(f"理解为“{normalized}”。输入“确认修改”应用，其他输入将放弃。") from None
        if action == "undo":
            if not self.history:
                raise ValueError("没有可撤销的修改。")
            draft = deepcopy(self.history[-1])
            if "pick" not in draft:
                draft["pick"] = self._remaining(draft, self.snapshot)
            self.history.pop()
        elif action not in ("progress", "retry"):
            if draft == self.state:
                raise ValueError("当前已经采用这个选项。")
            for pid in draft["bookings"]:
                if pid not in draft["active"] or draft["intent"].get(self.catalog[pid]["kind"]) == "avoid":
                    raise ValueError("该站有预约，请先解除预约限制。此操作不会取消实际订单。")
            if isinstance(action, tuple) and action[0] == "replace":
                if self.state["pick"].get("blocked"):
                    raise ValueError("请先解决时间冲突或指定替换地点。")
                _, old, new = action
                retained = [k for k in self.state["pick"]["route"]["order"][1:-1] if k != old]
                draft["pinned"].add(new)
                pinned = dict(draft["intent"])
                for k in [*retained, new]:
                    pinned[self.catalog[k]["kind"]] = "must"
                draft["pick"] = self._plan(dict(draft, intent=pinned, active=[*retained, new]))
                for visit in draft["pick"]["visits"]:
                    visit["requested"] = draft["intent"].get(visit["category"], "none")
                if new not in draft["pick"]["route"]["order"]:
                    raise ValueError("替代地点无法排入当前行程，保留原路线。")
            else:
                for v in self.state["pick"]["visits"]:
                    k = v["category"]
                    if k in draft["stays"] and draft["stays"][k] != self.state["stays"].get(k):
                        draft.setdefault("retain", set()).add(v["sourceId"])
                try:
                    draft["pick"] = self._plan(draft)
                except NoRoute:
                    self._suggest(draft)
                    raise
                draft.pop("retain", None)
                draft.pop("confirmOrder", None)
            self.history.append(self.state)
        previous = self.state["pick"]
        self.state = draft
        self.revision += 1
        output = self._output()
        current = output["suggestion"]
        if isinstance(action, tuple) and action[0] == "experience":
            _, old, new, evidence = action
            output["substitution"] = dict(previous=self.catalog[old]["place"],
                                          replacement=self.catalog[new]["place"], evidence=evidence)
        if action == "progress" or (not isinstance(action, tuple) and action.startswith("queues:")):
            try:
                output["keepStops"] = self._keep_stops(previous, current)
            except ValueError:
                self.pending = None
        if current and not previous.get("blocked"):
            before = previous["route"]
            if action == "progress":
                before = dict(before, order=before["order"][1:], legs=before["legs"][1:],
                              knownFen=before["knownFen"] - (before["legs"][0]["feeFen"] or 0))
            stops = [dict(stopId=k, place=item["place"], reserved=k in draft["bookings"],
                          locked=draft["intent"].get(item["kind"]) == "must")
                     for k, item in self.catalog.items()]
            output["impact"] = change_card(before, current["route"], stops, current["basis"])
        if not current or previous.get("blocked") or action == "progress":
            if current and action == "progress":
                output["removedVisits"] = [v["place"] for v in previous["visits"][1:]
                                           if v["sourceId"] not in current["route"]["order"]]
            self.receipts[operation_id] = request, deepcopy(output)
            return self._present(output)
        output["removedVisits"] = [v["place"] for v in previous["visits"]
                                   if v["sourceId"] not in current["route"]["order"]]
        output["change"] = dict(
            walkMeters=current["walkMeters"] - previous["walkMeters"],
            arrivalMinutes=int((instant(current["arrival"]) - instant(previous["arrival"])).total_seconds() / 60),
            slackMinutes=current["route"]["slack"] - previous["route"]["slack"])
        self.receipts[operation_id] = request, deepcopy(output)
        return self._present(output)


def display(output):
    if output.get("keepStops"):
        alt = output["keepStops"]
        print(f"保留原站点的建议 · 将{alt['place']}停留缩至 {alt['stay']} 分钟，"
              f"扣缓冲余 {alt['slack']} 分钟。输入“接受建议”生效。")
    if output["status"] == "finished":
        print(f"已于 {output['arrival'][11:16]} 抵达{output['destination']}，本次行程结束。")
        return
    if output.get("progress"):
        last = output["progress"][-1]
        print(f"已完成 {len(output['progress'])} 站 · {last['departure'][11:16]} 从{last['place']}离开，以下仅计剩余行程")
    if output.get("blocked"):
        print("已保留离站进度。 " + output["blocked"])
        if output["pendingStops"]:
            print("待调整 · " + "、".join(output["pendingStops"]))
        direct = output["direct"]
        if direct:
            print(f"仅供比较，直返预计 {direct['arrival'][11:16]} 抵达，"
                  f"步行 {direct['walkMeters']} 米，扣缓冲余 {direct['slack']} 分钟。")
            if direct["slack"] < 0:
                print("直返也无法满足截止时间，请核对返程安排。")
            elif output["pendingStops"]:
                print("可输入“确认直接返程”跳过后续站点，实际预约不会取消。")
        else:
            print("当前步行限制或交通数据下无法估算直返。")
        return
    pick = output["suggestion"]
    fare = "票价待核实" if pick["fareFen"] is None else f"交通费约 {pick['fareFen']/100:g} 元"
    print(f"第 {output['revision'] + 1} 版 · " + " → ".join(pick["names"]))
    if output.get("substitution"):
        change = output["substitution"]
        print(f"换掉{change['previous']}，在{change['replacement']}保留原体验。{change['evidence']['activity']}")
    risk = pick["route"].get("risk", {})
    if risk.get("level") in ("watch", "tight"):
        critical = risk["critical"]
        label = {"appointment": "预约入场", "closing": "闭馆", "return": "返程"}[critical["kind"]]
        name = pick["names"][pick["route"]["order"].index(critical["stopId"])]
        print(f"按当前路程估算，晚出发超过 {critical['delayCapacity']} 分钟可能赶不上{name}的{label}时间。")
    group = {"solo": "独自出行", "friends": "和朋友一起", "parents": "和父母一起"}
    priority = {"less_walk": "少走路", "few_transfers": "少换乘", "fast": "最快到达"}
    source = {"memory": "已确认偏好", "explicit": "本次指定"}.get(pick["decision"]["source"], "默认")
    print(f"{group[output['companions']]} · {source} · {priority[pick['decision']['preference']]}")
    if output.get("maxWalk") is not None:
        label = "估计剩余步行上限" if output.get("progress") else "全程步行上限"
        print(f"{label} {output['maxWalk']} 米")
    for visit, stage in zip(pick["visits"], pick["route"]["timeline"]):
        if visit["sourceId"] in pick.get("savedStops", []):
            print(f"  {visit['place']}有你的收藏，抵达后可输入“我在{visit['place']}”。")
        print(f"  {visit['place']} · {stage['arrival'][11:16]} 抵达，排队 {stage['queue']} 分钟，"
              f"另等 {stage['wait']} 分钟，{stage['begin'][11:16]} 入场，停留 {stage['stay']} 分钟，"
              f"{stage['departure'][11:16]} 离开")
        if "admission" in visit:
            first, last = visit["admission"]
            slot = first if first == last else f"{first}–{last}"
            print(f"    预约入场 {slot} · 距最晚入场 {visit['entryMargin']} 分钟")
        if "openingHours" in visit:
            print(f"    营业时间（{visit['hoursSource']}）{'–'.join(visit['openingHours'])}，请核实")
    if output.get("removedVisits"):
        print("本版不再经过 " + "、".join(output["removedVisits"]))
    impact = output.get("impact")
    if impact:
        if impact["reordered"]:
            print("已调整剩余站点的先后顺序。")
        if impact["protected"]:
            print("保留必去或预约 · " + "、".join(impact["protected"]))
        print(f"已知费用变化 {impact['knownFen']/100:+g} 元" +
              ("，仍有费用待核实" if impact["feesIncomplete"] else ""))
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
    with ExitStack() as runtime:
        run(runtime)


def run(runtime):
    parser = argparse.ArgumentParser()
    start = parser.add_mutually_exclusive_group(required=True)
    start.add_argument("--request", help="Initial public outing request sent to SiliconFlow")
    start.add_argument("--resume", action="store_true", help="Resume a saved single-day trip")
    parser.add_argument("--model-follow", action="store_true",
                        help="Send unrecognized follow-ups and category order to SiliconFlow for confirmation")
    parser.add_argument("--follow", action="append", help="Replay one local edit. Repeat for multiple turns.")
    parser.add_argument("--tips-file", type=Path, help="Local JSON list of moderated first-party tips")
    parser.add_argument("--saved-file", type=Path, help="Private owner-approved inspiration links")
    parser.add_argument("--memory-file", type=Path, help="Local approved memory snapshot, never sent to a model")
    parser.add_argument("--owner")
    parser.add_argument("--trip-id")
    parser.add_argument("--trip-db", type=Path, help="Private local SQLite plan store")
    add_options(parser)
    args = parser.parse_args()
    if args.resume and not args.trip_db:
        parser.error("--resume requires --trip-db")
    if args.trip_db and (not args.owner or not args.trip_id or args.memory_file):
        parser.error("--trip-db requires --owner and --trip-id and a live B service instead of --memory-file")
    memory = None
    if args.memory_file:
        if not args.owner or not args.trip_id:
            parser.error("--memory-file requires --owner and --trip-id")
        memory = FileMemory(args.memory_file, args.owner, args.trip_id)
        memory.read()
    model_key = key("SILICONFLOW_API_KEY") if args.request or args.model_follow else None
    review = reviewer(args, parser, model_key)
    trips = None
    if args.trip_db:
        from .agent_runtime import agent_type
        from .trip_cli import TripCommands, TripStore, summary as saved_summary
        store = TripStore(args.trip_db)
        if args.resume:
            saved = store.read(args.owner, args.trip_id)
            print(saved_summary(saved))
            if not saved["trip"] or saved["trip"]["status"] == "finished" or saved["trip"].get("kind") == "multiday":
                return
        service = runtime.enter_context(agent_type())()
    token = key("AMAP_WEB_KEY")
    if not token:
        raise ValueError("missing key")
    contributions = (lambda: json.loads(args.tips_file.read_text(encoding="utf-8-sig"))) if args.tips_file else None
    options = dict(follow_model=model_key if args.model_follow else None, contributions=contributions,
                   memory=memory, locate=lambda name: resolve(name, token, details=True))
    if args.saved_file:
        from .recall_index import RecallIndex
        options["recall_index"] = RecallIndex(args.owner, args.trip_id,
            lambda: json.loads(args.saved_file.read_text(encoding="utf-8-sig")), service=service if args.trip_db else None)
    if args.resume:
        points = {s["stopId"]: s.get("point") for s in saved["trip"]["stops"]}
        trips = TripCommands.resume(service, store, args.owner, args.trip_id,
                                    BeijingModes(points, token, limit=32), **options)
        session = trips.session
    else:
        intent = extract(args.request, model_key)
        timing(intent, datetime.now(BEIJING))
        discovery = nearby(intent, token)
        if "reason" in discovery:
            raise ValueError(summary(discovery))
        points = dict(discovery["anchors"])
        for group in ("items", "reserves"):
            points.update({k: row["point"] for k, row in discovery[group].items()})
        session = OutingSession(discovery, intent, BeijingModes(points, token, limit=32), **options)
    print("加入、替换或保留玩法时，仅向高德检索公开地点名。请勿输入私人地址。")
    if args.model_follow:
        print("未识别的后续输入会交给硅基流动理解，请勿输入敏感信息。模型建议需确认。")
    print("途中可输入“15:20离开第一站，少走路”“直接返程”“16:30到达终点”。按手动报告重算，无自动定位。")
    print(f"路线预览 · {session.state['start']:%Y-%m-%d %H:%M} 出发，默认停留 20 分钟，"
          f"默认无排队，预留 {30 if session.discovery['rail'] else 10} 分钟。营业与入口待核实。")
    first = session.current()
    display(first)
    if args.trip_db:
        trips = trips or TripCommands(service, store, session, args.owner, args.trip_id)
        print(saved_summary(trips.seen))
        print("输入“采纳行程”复核并保存，也可输入“查看已存行程”或“撤销采纳”。")
    session.review = review
    if review and first["suggestion"] and first["suggestion"]["visits"]:
        print("正在补充公开网页线索…", flush=True)
        review.attach(session.state["pick"], session.catalog)
        updated = session.current()["suggestion"]
        for visit in updated["visits"]:
            if visit.get("web"):
                print("网页复核 · " + visit["place"])
                for line in web_notes(visit):
                    print(line)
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
            if text.startswith("我在") and args.saved_file:
                visits = [v for v in session.state["pick"]["visits"] if v["place"] == text[2:]]
                tip = session.at_stop(visits[0]["sourceId"], datetime.now(BEIJING).isoformat()) if len(visits) == 1 else None
                print(tip["action"] if tip else "当前站没有可用的收藏。")
                continue
            if trips and text in trips.commands:
                print(trips.run(text))
                continue
            if trips:
                trips.pending = None
            result = session.edit(text, session.revision, str(index))
            display(result)
            if result["status"] == "finished":
                break
        except ValueError as exc:
            if str(exc) == "REVISION_CONFLICT":
                print("记忆已更新，本次修改尚未应用。")
                display(session.current())
                continue
            print(f"未修改 · {exc}")


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
