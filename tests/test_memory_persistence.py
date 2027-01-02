import json
import shutil
import unittest
import uuid
from pathlib import Path

from memory import AgentError, AgentService

CLOCK = "2026-12-20T10:00:00+08:00"


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(__file__).resolve().parent / "_memory_state_tmp" / uuid.uuid4().hex
        self.directory.mkdir(parents=True)
        self.path = self.directory / "state.json"
        self.addCleanup(shutil.rmtree, self.directory.parent, True)

    def service(self, **kwargs):
        return AgentService(clock=lambda: CLOCK, storage_path=self.path, **kwargs)

    def test_restart_keeps_correction_and_operation_replay(self):
        service = self.service()
        captured = service.execute(
            "capture",
            {
                "operationId": "op-1",
                "baseRevision": 0,
                "owner": "u",
                "tripId": "demo",
                "rawText": "旧书店 B 窗边好看",
            },
        )
        source_id = captured["data"]["source"]["sourceId"]
        result = service.execute(
            "reconstruct",
            {
                "operationId": "op-2",
                "baseRevision": 1,
                "owner": "u",
                "tripId": "demo",
                "sourceIds": [source_id],
                "proposals": [
                    {
                        "place": "湖边书屋",
                        "assetId": "asset-1",
                        "claims": [
                            {
                                "field": "place",
                                "value": "湖边书屋",
                                "evidence": [
                                    {"kind": "quote", "sourceId": source_id,
                                     "snippet": "旧书店 B 窗边好看"}
                                ],
                            }
                        ],
                    }
                ],
            },
        )
        episode_id = result["data"]["episodes"][0]["episodeId"]
        correction = {
            "operationId": "op-3",
            "baseRevision": 2,
            "owner": "u",
            "targetType": "episode",
            "targetId": episode_id,
            "changes": {
                "status": "visited",
                "share": True,
                "tip": "傍晚窗边",
                "privateNote": "陪朋友去",
            },
        }
        service.execute("correct", correction)
        self.assertEqual(service.revision, 3)
        self.assertTrue(self.path.exists())
        self.assertFalse((self.directory / "state.json.tmp").exists())

        restarted = self.service()
        self.assertEqual(restarted.revision, 3)
        episode = restarted.get("episodes", episode_id, owner="u")
        self.assertEqual(episode["status"], "visited")
        self.assertTrue(episode["share"])
        self.assertEqual(episode["privateNote"], "陪朋友去")
        # A replayed operation returns the stored result after restart.
        replay = restarted.execute("correct", correction)
        self.assertEqual(replay["revision"], 3)
        self.assertEqual(restarted.revision, 3)
        # New writes continue from the persisted revision.
        next_result = restarted.execute(
            "capture",
            {
                "operationId": "op-4",
                "baseRevision": 3,
                "owner": "u",
                "rawText": "新的一条",
            },
        )
        self.assertEqual(next_result["revision"], 4)
        third = self.service()
        self.assertEqual(third.revision, 4)
        self.assertEqual(
            third.snapshot("demo", owner="u", include_private=True)["episodes"][0]["status"],
            "visited",
        )

    def test_corrupt_state_fails_closed(self):
        self.path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.service()
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{not json")
        self.path.write_text('{"schema": 1, "revision": -1}', encoding="utf-8")
        with self.assertRaises(ValueError):
            self.service()

    def test_save_failure_rolls_back_command(self):
        service = self.service()

        def fail():
            raise OSError("disk unavailable")

        service._persist = fail
        with self.assertRaises(AgentError) as raised:
            service.execute(
                "capture",
                {
                    "operationId": "op-1",
                    "baseRevision": 0,
                    "owner": "u",
                    "tripId": "demo",
                    "rawText": "不会保存成功",
                },
            )
        self.assertEqual(raised.exception.code, "PERSISTENCE_FAILED")
        self.assertEqual(service.revision, 0)
        self.assertEqual(service.snapshot("demo", owner="u")["assets"], [])
        self.assertFalse(self.path.exists())
        # The failed operation id can be retried with a fresh state.
        self.assertNotIn("op-1", service._operations)

    def test_feedback_and_jobs_persist(self):
        service = self.service()
        captured = service.execute(
            "capture",
            {
                "operationId": "op-1",
                "baseRevision": 0,
                "owner": "u",
                "rawText": "https://example.invalid/note",
            },
        )
        job_id = captured["data"]["jobId"]
        restarted = self.service()
        self.assertEqual(restarted.get("jobs", job_id, owner="u")["status"], "queued")
        feedback = restarted.execute(
            "feedback",
            {
                "operationId": "op-2",
                "baseRevision": 1,
                "owner": "u",
                "targetType": "recommendation",
                "targetId": "candidate-1",
                "action": "keep",
                "presentedIds": ["candidate-1"],
            },
        )
        self.assertEqual(feedback["revision"], 2)
        third = self.service()
        self.assertEqual(
            third.get("feedbacks", "feedback-1", owner="u")["action"], "keep"
        )


if __name__ == "__main__":
    unittest.main()
