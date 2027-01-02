import json
import unittest
from threading import Thread
from urllib.request import Request, urlopen
from http.server import ThreadingHTTPServer

from routes import desktop_bridge
from routes.app_api import AppHost


class AppApi(unittest.TestCase):
    def setUp(self):
        self.host = AppHost()

    def post(self, path, **data):
        return self.host.handle("/api/app/" + path, data)

    def memory(self, action, revision=None, op=None, **data):
        revision = self.host.service.revision if revision is None else revision
        return self.post("memory/" + action, operationId=op or action + str(revision),
                         baseRevision=revision, **data)

    def test_seed_matches_v1_fixture(self):
        state = self.post("memory/state")[1]["data"]
        got = {e["episodeId"]: (e["place"], e["status"], e["share"]) for e in state["trip"]["episodes"]}
        want = {e["episodeId"]: (e["place"], e["status"], e.get("share") is True)
                for e in self.host.trip["episodes"]}
        self.assertEqual(got, want)

    def test_dispute_removes_visit_and_stale_write_is_rejected(self):
        first = self.host.trip["episodes"][0]["episodeId"]
        revision = self.host.service.revision
        status, body = self.memory("verdict", episodeId=first, verdict="dispute")
        self.assertEqual(status, 200)
        episode = next(e for e in body["data"]["trip"]["episodes"] if e["episodeId"] == first)
        self.assertEqual((episode["status"], episode["share"]), ("unknown", False))
        status, body = self.memory("note", revision=revision, episodeId=first, text="晚到的旧写入")
        self.assertEqual((status, body["error"]), (409, "REVISION_CONFLICT"))

    def test_learn_then_forget(self):
        body = self.memory("learn", statement="我喜欢窗边的光")[1]["data"]
        item, = body["hypotheses"]
        self.assertEqual(item["status"], "enabled")
        self.assertEqual(self.memory("forget", id=item["id"])[1]["data"]["hypotheses"], [])

    def test_compose_never_returns_private_note(self):
        status, body = self.memory("compose", audience="friends")
        self.assertEqual(status, 200)
        for episode in self.host.trip["episodes"]:
            if episode.get("privateNote"):
                self.assertNotIn(episode["privateNote"], json.dumps(body["data"]["result"], ensure_ascii=False))

    def test_days_preview_adopt_undo(self):
        made = self.post("days/suggest", operationId="s", tripRevision=0)[1]["data"]
        self.assertTrue(made["canAdopt"])
        proposal = made["proposal"]
        self.assertIsNone(self.post("days/state")[1]["data"]["trip"])
        adopted = self.post("days/adopt", operationId="a", tripRevision=0, proposalId=proposal["proposalId"],
                            confirmationId=proposal["confirmationId"])[1]["data"]
        self.assertTrue(adopted["adopted"])
        self.post("days/undo", operationId="u", tripRevision=adopted["tripRevision"])
        self.assertIsNone(self.post("days/state")[1]["data"]["trip"])

    def test_days_optimize_and_memory_change_invalidates_preview(self):
        proposal = self.post("days/suggest", operationId="s", tripRevision=0)[1]["data"]["proposal"]
        date = proposal["route"]["days"][0]["date"]
        status, body = self.post("days/edit", operationId="e", tripRevision=0, proposalId=proposal["proposalId"],
                                 arrange=[dict(date=date, mode="fast")])
        self.assertEqual(status, 200)
        proposal = body["data"]["proposal"]
        self.memory("learn", statement="我喜欢窗边的光")
        with self.assertRaises(ValueError):
            self.post("days/adopt", operationId="a", tripRevision=0, proposalId=proposal["proposalId"],
                      confirmationId=proposal["confirmationId"])

    def test_http_forwarding(self):
        desktop_bridge.APP = None
        server = ThreadingHTTPServer(("127.0.0.1", 0), desktop_bridge.Handler)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        request = Request(f"http://127.0.0.1:{server.server_port}/api/app/memory/state", data=b"{}",
                          headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=10) as response:
            self.assertTrue(json.load(response)["ok"])


if __name__ == "__main__":
    unittest.main()
