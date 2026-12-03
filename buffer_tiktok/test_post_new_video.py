import unittest
from unittest.mock import patch, call
from buffer_tiktok import post_new_video as pub

class BufferTiktokSafetyTests(unittest.TestCase):

    def test_seasonal_candidates_only_publish_on_their_own_date(self):
        import datetime as dt
        from pathlib import Path
        clip = Path("new-ai-cat-20261225-s10-christmas-morning.mp4")
        self.assertTrue(pub.current_seasonal_window(clip, dt.date(2026, 12, 25)))
        self.assertFalse(pub.current_seasonal_window(clip, dt.date(2026, 12, 26)))
        self.assertTrue(pub.current_seasonal_window(
            Path("new-ai-cat-20261203-s10-doing-yoga.mp4"), dt.date(2026, 12, 26)))

    def test_reviewed_seasonal_exact_date_hash_and_no_second_episode(self):
        import datetime as dt
        import hashlib, json, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            review = root / "approved.json"
            rel = "social_videos/story-parts/new-ai-cat-20261204-s10-christmas-tree-lights/shot00.mp4"
            clip = root / rel
            clip.parent.mkdir(parents=True)
            clip.write_bytes(b"one approved native holiday clip")
            digest = hashlib.sha256(clip.read_bytes()).hexdigest()
            d = {"date": "2026-12-04", "review": "realistic", "path": rel,
                 "sha256": digest, "caption": "Holiday cat #AIGenerated"}
            review.write_text(json.dumps(d))
            with patch.object(pub, "ROOT", root), patch.object(pub, "SEASONAL_REVIEW", review):
                day = dt.date(2026, 12, 4)
                self.assertEqual(pub.approved_seasonal_candidate(day, {}), (clip, digest, d["caption"]))
                self.assertIsNone(pub.approved_seasonal_candidate(day + dt.timedelta(days=1), {}))
                self.assertIsNone(pub.approved_seasonal_candidate(day, {"other": {"source": rel, "status": "reserved"}}))
                clip.write_bytes(b"changed")
                self.assertIsNone(pub.approved_seasonal_candidate(day, {}))

    def test_shorter_duration_is_scoped_to_reviewed_route(self):
        from pathlib import Path
        info = {"streams": [{"codec_type": "video", "codec_name": "h264", "avg_frame_rate": "25/1"}],
                "format": {"duration": "3.08"}}
        clip = Path("exact-reviewed.mp4")
        with patch.object(pub, "ffprobe", return_value=info):
            self.assertEqual(pub.ready_video(clip, minimum_seconds=3.0, require_silent=True), clip)
            with self.assertRaises(RuntimeError):
                pub.ready_video(clip)
            info["streams"].append({"codec_type": "audio"})
            with self.assertRaisesRegex(RuntimeError, "silent"):
                pub.ready_video(clip, minimum_seconds=3.0, require_silent=True)

    def test_recovery_cannot_flood_15_short_posts(self):
        self.assertEqual(pub.MAX_PER_24H, 3)
        self.assertGreaterEqual(pub.MIN_PUBLISH_SECONDS, 8)

    def test_recovery_rejects_3_second_video_even_if_buffer_accepts_it(self):
        from pathlib import Path
        fake = {"streams": [{"codec_type": "video", "codec_name": "h264",
                 "avg_frame_rate": "25/1"}],
                "format": {"duration": "3.08"}}
        with patch.object(pub, "ffprobe", return_value=fake):
            with self.assertRaisesRegex(RuntimeError, "shorter than permitted"):
                pub.ready_video(Path("social_videos/old-3-second.mp4"))

    def test_new_single_shot_slow_motion_is_labeled_and_8_seconds(self):
        good = {
            "validation": {"seconds": 9.4}, "unique_original_shots": 1,
            "quota_rescue_slow_motion": True,
            "original_text_to_video": True,
            "no_repeated_or_looped_footage": True, "no_audio_verified": True,
            "source_original_video_seconds": 3.08,
            "source_original_sha256": "a" * 64,
        }
        self.assertTrue(pub.is_eligible_original_story(good))
        for bad in (
            dict(good, quota_rescue_slow_motion=False),
            dict(good, unique_original_shots=0),
            dict(good, validation={"seconds": 3.08}),
            dict(good, no_repeated_or_looped_footage=False),
        ):
            self.assertFalse(pub.is_eligible_original_story(bad))

    def test_connects_only_requested_handle(self):
        def response(key, query, variables=None):
            if "organizations" in query:
                return {"account": {"organizations": [{"id":"org-1","name":"Test"}]}}
            return {"channels": [
                {"id":"wrong","name":"another_creator","service":"tiktok","externalLink":"https://www.tiktok.com/@another_creator","isDisconnected":False,"isLocked":False},
                {"id":"ours","name":"photofiver.photof","service":"tiktok","externalLink":"https://www.tiktok.com/@photofiver.photof","isDisconnected":False,"isLocked":False}
            ]}
        with patch.object(pub,"gql",side_effect=response):
            self.assertEqual(pub.verify_tiktok_channel("fake"),"ours")
            with self.assertRaisesRegex(RuntimeError,"Cannot uniquely verify"):
                pub.verify_tiktok_channel("fake","wrong")

    def test_refuses_other_channel(self):
        with patch.object(pub,"gql",side_effect=[
             {"account":{"organizations":[{"id":"org-1"}]}},
             {"channels":[{"id":"bad","name":"other","service":"tiktok","isDisconnected":False,"isLocked":False}]}]):
            with self.assertRaisesRegex(RuntimeError,"Cannot uniquely verify"):
                pub.verify_tiktok_channel("fake")

    def test_locked_target_rejected(self):
        with patch.object(pub,"gql",side_effect=[
             {"account":{"organizations":[{"id":"org-1"}]}},
             {"channels":[{"id":"ours","name":"photofiver.photof","service":"tiktok","isDisconnected":False,"isLocked":True}]}]):
            with self.assertRaisesRegex(RuntimeError,"disconnected or locked"):
                pub.verify_tiktok_channel("fake")

    def test_commit_when_changes_exist(self):
        with patch.object(pub,"git") as git, patch.object(pub.subprocess,"call",return_value=1):
            pub.commit_changes("buffer_tiktok/attempts.json")
            self.assertTrue(any(x.args[0] == "commit" for x in git.call_args_list))
            self.assertTrue(any(x.args[0] == "push" for x in git.call_args_list))

    def test_no_commit_when_clean(self):
        with patch.object(pub,"git") as git, patch.object(pub.subprocess,"call",return_value=0):
            pub.commit_changes("buffer_tiktok/attempts.json")
            self.assertFalse(any(x.args[0] == "commit" for x in git.call_args_list))

    def test_no_credentials_means_no_post(self):
        with patch.dict(pub.os.environ,{"BUFFER_API_KEY":"","BUFFER_TIKTOK_CHANNEL_ID":""}):
            with patch.object(pub,"gql") as gql:
                self.assertIsNone(pub.main())
                gql.assert_not_called()

    def test_coffee_caption_mentions_topic_and_discloses_ai(self):
        from pathlib import Path
        from buffer_tiktok.captions import make_caption
        text = make_caption(Path("social_videos/new-coffee-cat.mp4"))
        self.assertIn("coffee", text.lower())
        self.assertIn("#AIGenerated", text)
        self.assertIn("?", text)
        self.assertLess(len(text), 2200)

    def test_custom_caption_adds_disclosure(self):
        import tempfile, json
        from pathlib import Path
        from buffer_tiktok.captions import make_caption
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "new-special-cat.mp4"
            source.with_suffix(".json").write_text(
                json.dumps({"caption": "The secret life of cats! #Cats"}), encoding="utf-8")
            text = make_caption(source)
            self.assertIn("#AIGenerated", text)
            self.assertIn("The secret life", text)

    def test_neutral_fallback_does_not_invent_scene(self):
        from pathlib import Path
        from buffer_tiktok.captions import make_caption
        text = make_caption(Path("social_videos/new-special-2026.mp4"))
        self.assertTrue("AI cat" in text or "imaginary cat" in text)
        self.assertIn("#AIGenerated", text)

if __name__ == "__main__":
    unittest.main()
