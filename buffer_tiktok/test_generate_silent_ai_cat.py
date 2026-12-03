import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from buffer_tiktok import generate_silent_ai_cat as gen

class SilentCatScheduleAndMediaTests(unittest.TestCase):
    def test_festive_day_range_and_unique_secular_plan(self):
        self.assertIsNone(gen.holiday_slot(dt.date(2026, 12, 2)))
        self.assertIsNone(gen.holiday_slot(dt.date(2026, 12, 26)))
        self.assertEqual(gen.holiday_slot(dt.date(2026, 12, 3)), 11)
        self.assertEqual(gen.holiday_slot(dt.date(2026, 12, 25)), 10)
        slugs, looks = set(), set()
        for offset in range(23):
            day = dt.date(2026, 12, 3) + dt.timedelta(days=offset)
            slot = gen.holiday_slot(day)
            stamp = day.strftime("%Y%m%d")
            slug, action, _, tags = gen.choose_scene(stamp, slot)
            self.assertTrue(slug.startswith("christmas-"))
            self.assertIn("#AICat", tags)
            look = gen.choose_look(stamp, slot)
            slugs.add(slug)
            looks.add(look)
            self.assertFalse(gen.choose_scene(stamp, 0)[0].startswith("christmas-"))
            prompt = gen.festive_video_prompt(action, look, "natural linen")
            self.assertIn("no religious", prompt)
            self.assertIn("Nothing appears", prompt)
            self.assertIn("COMPLETELY SILENT", prompt)
        self.assertEqual(len(slugs), 23)
        self.assertEqual(len(looks), 23)
        self.assertFalse(gen.choose_scene("20261226", 10)[0].startswith("christmas-"))

    def test_festive_slot_respects_earlier_generated_yoga_and_no_duplicates(self):
        with tempfile.TemporaryDirectory() as td, patch.object(gen, "DEST", Path(td)):
            (Path(td) / "new-ai-cat-20261203-s10-doing-yoga.mp4").touch()
            now = dt.datetime(2026, 12, 3, 18, 0, tzinfo=dt.timezone.utc)
            self.assertEqual(gen.next_due_slot(now), ("20261203", 11))
            festive = Path(td) / "new-ai-cat-20261203-s11-christmas-gift-box.mp4"
            festive.touch()
            festive.with_suffix(".json").write_text('{"unique_original_shots": 1}')
            self.assertEqual(gen.next_due_slot(now), ("20261203", 11))
            festive.with_suffix(".json").write_text('{"unique_original_shots": 3}')
            self.assertNotEqual(gen.next_due_slot(now), ("20261203", 11))
            early = dt.datetime(2026, 12, 4, 15, 59, tzinfo=dt.timezone.utc)
            self.assertNotEqual(gen.next_due_slot(early), ("20261204", 10))
            tomorrow = early.replace(hour=16, minute=0)
            self.assertEqual(gen.next_due_slot(tomorrow), ("20261204", 10))

    def test_15_uniform_slots(self):
        self.assertEqual(gen.SLOT_MINUTES, 96)
        vals=[i*96 for i in range(15)]
        self.assertEqual(vals[-1], 1344)
        self.assertEqual([b-a for a,b in zip(vals,vals[1:])],[96]*14)
        self.assertEqual(1440-vals[-1], 96)

    def test_slot_by_utc_time(self):
        day="20261116"
        for slot in range(15):
            minute=slot*96
            clock=dt.datetime(2026,11,16,minute//60,minute%60,tzinfo=dt.timezone.utc)
            self.assertEqual(gen.utc_slot(clock),(day,slot))

    def test_all_scenes_friendly_english(self):
        self.assertGreaterEqual(len(gen.SCENES),25)
        for slug,action,caption,tags in gen.SCENES:
            self.assertTrue(slug and action and caption)
            self.assertIn("#AICat",tags)
            self.assertEqual(len((slug,action,caption,tags)),4)
            self.assertTrue(all(ord(ch)<128 for ch in slug))

    def test_no_text_or_audio_in_prompt(self):
        p=gen.video_prompt("folds a towel")
        self.assertIn("NO text",p)
        self.assertIn("COMPLETELY SILENT",p)
        self.assertIn("NO cartoon",p)
        self.assertIn("photorealistic",p)

    def test_distinct_filename_per_daily_slot(self):
        filenames={str(gen.output_paths("20261116",s,"test")[0]) for s in range(15)}
        self.assertEqual(len(filenames),15)
        self.assertFalse(any(".." in n for n in filenames))

    def test_ffprobe_rejects_audio(self):
        sample={"streams":[
            {"codec_type":"video","width":720,"height":1280,
             "codec_name":"h264","avg_frame_rate":"25/1"},
            {"codec_type":"audio","codec_name":"aac"}],
            "format":{"duration":"9.2"}}
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/"video.mp4"
            f.write_bytes(b"0"*50000)
            class Response:
                stdout=json.dumps(sample)
            with patch.object(gen,"run",return_value=Response()):
                with self.assertRaisesRegex(ValueError,"NO AUDIO"):
                    gen.validate_video(f)

    def test_ffprobe_accepts_silent_h264(self):
        sample={"streams":[
            {"codec_type":"video","width":720,"height":1280,
             "codec_name":"h264","avg_frame_rate":"25/1"}],
            "format":{"duration":"9.2"}}
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/"video.mp4"
            f.write_bytes(b"0"*50000)
            class Response:
                stdout=json.dumps(sample)
            with patch.object(gen,"run",return_value=Response()):
                details=gen.validate_video(f)
                self.assertEqual(details["audio_streams"],0)
                self.assertEqual(details["fps"],25)

    def test_model_outputs_are_never_reused_on_provider_error(self):
        with patch("gradio_client.Client",side_effect=RuntimeError("quota exhausted")):
            with self.assertRaisesRegex(RuntimeError,"No free AI video provider"):
                gen.obtain_generated_video("cat story",123)

    def test_ltx_fallback_clamps_out_of_range_seed(self):
        with tempfile.TemporaryDirectory() as td:
            sample = Path(td) / "fresh-cat.mp4"
            sample.write_bytes(b"video-data" * 4000)
            test_case = self

            class FakeClient:
                def __init__(self, model):
                    self.model = model

                def predict(self, *args, **kwargs):
                    if self.model.startswith("mastaP/"):
                        raise RuntimeError("anonymous GPU quota exhausted")
                    test_case.assertGreaterEqual(args[5], 0)
                    test_case.assertLessEqual(args[5], 2147483647)
                    return str(sample)

            with patch("gradio_client.Client", side_effect=FakeClient):
                result, model = gen.obtain_generated_video(
                    "original AI cat clip", 4019789778)
                self.assertEqual(result, sample)
                self.assertEqual(model, "Lightricks/LTX-2.5")

    def test_third_public_provider_after_two_failures(self):
        with tempfile.TemporaryDirectory() as td:
            video = Path(td) / "fresh-distilled.mp4"
            video.write_bytes(b"new-motion" * 5000)
            class FakeClient:
                def __init__(self, model):
                    self.model = model
                def predict(self, *args, **kwargs):
                    if self.model != "Lightricks/ltx-video-distilled":
                        raise RuntimeError("other provider exhausted")
                    self.assert_noop = None
                    assert args[6] == "text-to-video"
                    assert kwargs["api_name"] == "/text_to_video"
                    return ({"video": {"path": str(video)}}, 123)
            with patch("gradio_client.Client", side_effect=FakeClient):
                result, model = gen.obtain_generated_video("photorealistic moving cat", 123)
                self.assertEqual(result, video)
                self.assertEqual(model, "Lightricks/ltx-video-distilled")

    def test_backfill_missed_daily_slot(self):
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(gen, "RECOVERY_START_DAY", dt.date(2026, 11, 18)), \
             patch.object(gen, "BACKFILL_START_DAY", dt.date(2026, 11, 17)), \
             patch.object(gen, "BACKFILL_START_SLOT", 0):
            previous = gen.DEST
            gen.DEST = Path(folder)
            try:
                # Slots 0 and 2 published, but slot 1 missed by GitHub cron.
                for n in (0, 2):
                    (gen.DEST / f"new-ai-cat-20261117-s{n:02d}-unique.mp4").write_bytes(b"existing")
                when = dt.datetime(2026, 11, 17, 4, 59, tzinfo=dt.timezone.utc)
                self.assertEqual(gen.next_due_slot(when), ("20261117", 1))
                for n in (1, 3):
                    (gen.DEST / f"new-ai-cat-20261117-s{n:02d}-unique.mp4").write_bytes(b"existing")
                self.assertIsNone(gen.next_due_slot(when))
            finally:
                gen.DEST = previous

    def test_backlog_survives_midnight_and_skips_prelaunch(self):
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(gen, "RECOVERY_START_DAY", dt.date(2026, 11, 18)):
            previous = gen.DEST
            gen.DEST = Path(folder)
            try:
                # Nothing was due before the bot existed.
                before_launch = dt.datetime(2026, 11, 16, 7, 0, tzinfo=dt.timezone.utc)
                self.assertIsNone(gen.next_due_slot(before_launch))
                # Yesterday had 15 slots total, starting from the first active
                # slot 5; a failed one remains due, even the following day.
                for n in range(5, 15):
                    if n == 9:
                        continue
                    (gen.DEST / f"new-ai-cat-20261116-s{n:02d}-unique.mp4").write_bytes(b"existing")
                next_morning = dt.datetime(2026, 11, 17, 4, 0, tzinfo=dt.timezone.utc)
                self.assertEqual(gen.next_due_slot(next_morning), ("20261116", 9))
                (gen.DEST / "new-ai-cat-20261116-s09-unique.mp4").write_bytes(b"existing")
                self.assertEqual(gen.next_due_slot(next_morning), ("20261117", 0))
                for n in range(3):
                    (gen.DEST / f"new-ai-cat-20261117-s{n:02d}-unique.mp4").write_bytes(b"existing")
                self.assertIsNone(gen.next_due_slot(next_morning))
            finally:
                gen.DEST = previous


    def test_recovery_only_three_daily_slots_with_no_prior_day_backlog(self):
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(gen, "DEST", Path(folder)):
            # Missed 3-second historical clips from Nov 16 are not backfilled.
            at_first = dt.datetime(2026, 11, 18, 8, 10, tzinfo=dt.timezone.utc)
            self.assertEqual(gen.next_due_slot(at_first), ("20261118", 0))
            (Path(folder) / "new-ai-cat-20261118-s00-first.mp4").write_bytes(b"clip")
            self.assertEqual(gen.next_due_slot(at_first), ("20261118", 5))
            (Path(folder) / "new-ai-cat-20261118-s05-second.mp4").write_bytes(b"clip")
            self.assertIsNone(gen.next_due_slot(at_first))
            at_third = dt.datetime(2026, 11, 18, 16, 20, tzinfo=dt.timezone.utc)
            self.assertEqual(gen.next_due_slot(at_third), ("20261118", 10))

    def test_two_nov20_missed_recovery_slots_survive_midnight(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(gen, "DEST", Path(folder)):
            at_1430 = dt.datetime(2026, 11, 20, 14, 30, tzinfo=dt.timezone.utc)
            self.assertEqual(gen.next_due_slot(at_1430), ("20261120", 0))
            (Path(folder) / "new-ai-cat-20261120-s00-first.mp4").write_bytes(b"completed")
            self.assertEqual(gen.next_due_slot(at_1430), ("20261120", 5))
            tomorrow = dt.datetime(2026, 11, 21, 9, 5, tzinfo=dt.timezone.utc)
            self.assertEqual(gen.next_due_slot(tomorrow), ("20261120", 5))
            (Path(folder) / "new-ai-cat-20261120-s05-second.mp4").write_bytes(b"completed")
            self.assertEqual(gen.next_due_slot(tomorrow), ("20261121", 0))

    def test_resume_partial_older_original_before_starting_new_day(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(gen, "DEST", Path(folder)):
            previous = Path(folder) / "story-parts" / "new-ai-cat-20261117-s10-planting-tulip"
            previous.mkdir(parents=True)
            (previous / "shot00.mp4").write_bytes(b"saved new original shot")
            now = dt.datetime(2026, 11, 18, 8, 10, tzinfo=dt.timezone.utc)
            self.assertEqual(gen.next_due_slot(now), ("20261117", 10))
            (Path(folder) / "new-ai-cat-20261117-s10-planting-tulip.mp4").write_bytes(b"completed")
            self.assertEqual(gen.next_due_slot(now), ("20261118", 0))

    def test_recovery_rejects_legacy_three_second_content(self):
        probe = {"streams": [
            {"codec_type": "video", "width": 720, "height": 1280,
             "codec_name": "h264", "avg_frame_rate": "25/1"}],
            "format": {"duration": "3.08"}}
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "old-short.mp4"
            video.write_bytes(b"0" * 50000)
            class Response:
                stdout = json.dumps(probe)
            with patch.object(gen, "run", return_value=Response()):
                with self.assertRaisesRegex(ValueError, "duration"):
                    gen.validate_video(video)

    def test_exactly_100_distinct_friendly_human_activities(self):
        self.assertEqual(len(gen.SCENES), 100)
        self.assertEqual(len(set(x[0] for x in gen.SCENES)), 100)
        self.assertEqual(len(gen.CAT_LOOKS), 16)
        self.assertEqual(len(gen.ENVIRONMENT_STYLES), 17)

    def test_365_days_have_distinct_full_visual_concepts(self):
        # 15 slots/day x 365 days = 5,475 prompts.
        # A complete (action, cat appearance, environment) combination cannot repeat.
        first = dt.date(2026, 11, 17)
        seen = set()
        for days in range(365):
            stamp = (first + dt.timedelta(days=days)).strftime("%Y%m%d")
            scenes_per_day = set()
            looks_per_day = set()
            for slot in range(15):
                activity = gen.choose_scene(stamp, slot)[0]
                look = gen.choose_look(stamp, slot)
                room = gen.choose_environment(stamp, slot)
                concept = (activity, look, room)
                self.assertNotIn(concept, seen)
                seen.add(concept)
                scenes_per_day.add(activity)
                looks_per_day.add(look)
            self.assertEqual(len(scenes_per_day), 15)
            self.assertEqual(len(looks_per_day), 15)
        self.assertEqual(len(seen), 365 * 15)

    def test_prompt_uses_new_coat_color_and_background_without_sound_or_text(self):
        p = gen.video_prompt("carefully folds a towel",
                             "fluffy solid black domestic longhair with amber eyes",
                             "soft dusty-rose and warm walnut color palette")
        self.assertIn("solid black", p)
        self.assertIn("dusty-rose", p)
        self.assertNotIn("living ginger British Shorthair CAT", p)
        self.assertIn("COMPLETELY SILENT", p)
        self.assertIn("NO text", p)

    def test_no_second_generated_post_for_same_existing_daily_slot(self):
        with tempfile.TemporaryDirectory() as folder:
            previous = gen.DEST
            gen.DEST = Path(folder)
            try:
                existing = Path(folder) / "new-ai-cat-20261116-s05-original-scene.mp4"
                existing.write_bytes(b"previously published video")
                with patch.object(gen, "next_due_slot", return_value=("20261116", 5)), \
                     patch.object(gen, "obtain_generated_video") as call:
                    gen.generate()
                    call.assert_not_called()
            finally:
                gen.DEST = previous

if __name__ == "__main__":
    unittest.main()
