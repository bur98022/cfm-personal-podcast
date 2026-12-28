import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

from src import run_weekly, two_episode
from src.cfm_fetch import fetch_cfm_week_text
from src.episode_formats import NEW_TITLES, expected_mp3_names

ROOT = Path(__file__).resolve().parents[1]
PASSAGE = " ".join(["Sample spoken scripture reflection and an invitation."] * 40)
SCRIPTURE_PASSAGE = PASSAGE.replace("Sample spoken scripture reflection", "Scripture describes wine at Cana", 1)
DRAFT = {key: PASSAGE for key in two_episode.PASSAGES} | {"passage_2": SCRIPTURE_PASSAGE}
BODY = "\n\n".join(DRAFT.values())
APPROVED = {"approved": True, "passage": 0, "reason": ""}
BASE = "https://www.churchofjesuschrist.org/study/manual/come-follow-me-for-home-and-church-new-testament-2027/"


class CurriculumTests(unittest.TestCase):
    def test_full_official_calendar(self):
        index = json.loads((ROOT / "cfm_index/cfm_2027_index.json").read_text())
        self.assertEqual(len(index), 52)
        self.assertEqual(len({r["url"] for r in index}), 52)
        for i, record in enumerate(index):
            start = date(2026, 12, 28) + timedelta(weeks=i)
            self.assertEqual(record["week"], i + 1)
            self.assertEqual(record["start_date"], start.isoformat())
            self.assertEqual(record["end_date"], (start + timedelta(days=6)).isoformat())
            self.assertTrue(record["url"].startswith(BASE))
        self.assertEqual(index[0]["scripture_blocks"], "Matthew 1; Luke 1")
        self.assertEqual(index[5]["scripture_blocks"], "John 2–4")
        self.assertEqual(index[-1]["scripture_blocks"], "Christmas")

    def test_cutover_and_easter_are_date_based(self):
        prior_year, _ = run_weekly.select_curriculum("2026-12-21")
        new_year, first = run_weekly.select_curriculum("2026-12-28")
        _, easter = run_weekly.select_curriculum("2027-03-22")
        _, after = run_weekly.select_curriculum("2027-03-29")
        self.assertEqual((prior_year, new_year, first["week"]), (2026, 2027, 1))
        self.assertEqual(easter["url"], BASE + "14?lang=eng")
        self.assertEqual(after["url"], BASE + "13?lang=eng")
        with self.assertRaises(SystemExit):
            run_weekly.select_curriculum("2026-12-27")

    @patch("src.cfm_fetch.requests.get")
    def test_english_language_aliases_and_wrong_language_rejected(self, get):
        url = BASE + "01?lang=eng"
        uri = "/manual/come-follow-me-for-home-and-church-new-testament-2027/01"
        content = "Sample lesson text. " * 50
        for lang in ("en", "eng", "spa", "es", ""):
            with self.subTest(lang=lang):
                response = MagicMock(url=url)
                response.text = f'<article data-content-type="chapter" data-uri="{uri}" lang="{lang}"><div class="body-block">{content}</div></article>'
                get.return_value = response
                if lang in ("en", "eng"):
                    self.assertIn(content.strip(), fetch_cfm_week_text(url, strict_lesson=True))
                else:
                    with self.assertRaisesRegex(ValueError, "requested 2027 English lesson"):
                        fetch_cfm_week_text(url, strict_lesson=True)

    @patch("src.cfm_fetch.requests.get")
    def test_wrong_lesson_rejected(self, get):
        response = MagicMock(url=BASE + "01?lang=eng")
        response.text = '<article data-content-type="chapter" data-uri="/manual/wrong" lang="eng"><div class="body-block">Wrong</div></article>'
        get.return_value = response
        with self.assertRaisesRegex(ValueError, "requested 2027 English lesson"):
            fetch_cfm_week_text(response.url, strict_lesson=True)


class ScriptTests(unittest.TestCase):
    def test_structured_narration(self):
        self.assertEqual(two_episode.passages_to_script(dict(reversed(list(DRAFT.items())))), BODY)
        for bad in (None, {"passage_1": "incomplete"},
                    DRAFT | {"passage_1": "SHOW NOTES:\n- Notes"},
                    DRAFT | {"passage_1": "   "},
                    DRAFT | {"passage_2": 100},
                    DRAFT | {"extra": "Unexpected"}):
            self.assertIsNone(two_episode.passages_to_script(bad))

    @patch("src.two_episode.generate_structured")
    def test_shortness_and_editorial_retries_target_only_failed_passages(self, gen):
        short = DRAFT | {"passage_1": "Seven words aren't enough for this passage."}
        unsafe = PASSAGE.replace("Sample spoken", "Grab a coffee", 1)
        rejected = {"approved": False, "passage": 1, "reason": "Grab a coffee is a modern example"}
        gen.side_effect = [short, {"passage_1": unsafe}, rejected, {"passage_1": PASSAGE},
                           APPROVED, DRAFT, APPROVED]
        self.assertEqual(two_episode.get_scripts("script instruction"), [BODY, BODY])
        calls = [call.args for call in gen.call_args_list]
        self.assertEqual(calls[1][1], "cfm_passage")
        self.assertEqual(set(calls[1][2]), {"passage_1"})
        self.assertIn("Grab a coffee", calls[2][0])
        self.assertIn("wine at Cana", calls[2][0])
        self.assertIn("Grab a coffee is a modern example", calls[3][0])
        self.assertIn("episode 2", calls[5][0])
        self.assertIn("Prior episode (reference only", calls[5][0])

    @patch("src.two_episode.generate_structured")
    def test_neutral_examples_do_not_need_context_disambiguation(self, gen):
        neutral = {key: PASSAGE for key in two_episode.PASSAGES}
        self.assertEqual(two_episode.editorial_result(neutral), ("approved", 0, ""))
        gen.assert_not_called()
        self.assertIsNotNone(two_episode.EXAMPLE_CUE.search("They go for a drink after work."))
        self.assertIsNotNone(two_episode.EXAMPLE_CUE.search("He ordered a cappuccino."))

    @patch("src.two_episode.generate_structured")
    def test_invalid_editorial_response_fails_closed(self, gen):
        gen.side_effect = [DRAFT, {"approved": 1}, None, {"approved": False},
                           {"approved": True, "passage": 2, "reason": ""}]
        with self.assertRaisesRegex(SystemExit, "editorial response unavailable or invalid.*No audio recorded"):
            two_episode.get_scripts("script instruction")
        self.assertEqual([call.args[1] for call in gen.call_args_list], ["cfm_episode"] + ["cfm_editorial"] * 4)

    @patch("src.script_writer.OpenAI")
    def test_responses_api_requests_strict_schema(self, client):
        from src.script_writer import generate_structured
        create = client.return_value.responses.create
        create.return_value = MagicMock(status="completed", output_text='{"approved": true}')
        properties = {"approved": {"type": "boolean"}}
        self.assertEqual(generate_structured("policy", "cfm_editorial", properties), {"approved": True})
        fmt = create.call_args.kwargs["text"]["format"]
        self.assertEqual(fmt["type"], "json_schema")
        self.assertTrue(fmt["strict"])
        self.assertFalse(fmt["schema"]["additionalProperties"])
        self.assertEqual(fmt["schema"]["required"], ["approved"])
        create.return_value.status = "incomplete"
        self.assertIsNone(generate_structured("policy", "cfm_editorial", properties))


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class PipelineTests(unittest.TestCase):
    def test_preview_pair_rss_and_id3(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            clip = work / "fixture.mp3"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                            "-t", "300", str(clip)], check=True)
            canned_parts = [clip.read_bytes()] * 2
            env = {"OPENAI_API_KEY": "offline-fixture", "GITHUB_REPOSITORY": "example/cfm",
                   "TARGET_START_DATE": "2026-12-28"}
            previous = Path.cwd()
            os.chdir(work)
            try:
                with (patch.dict(os.environ, env, clear=False),
                      patch.object(run_weekly, "head_ok", return_value=False),
                      patch.object(run_weekly, "fetch_cfm_week_text", return_value="lesson reference") as loader,
                      patch.object(run_weekly, "load_master_prompt", return_value="{WEEK_TITLE} {SCRIPTURE_BLOCKS} {EXAMPLE_POLICY}"),
                      patch.object(two_episode, "generate_structured", side_effect=[DRAFT, APPROVED, DRAFT, APPROVED]) as model,
                      patch.object(two_episode, "tts_mp3_parts", return_value=canned_parts)):
                    run_weekly.main()
                loader.assert_called_once_with(BASE + "01?lang=eng", strict_lesson=True)
                self.assertIn("Matthew 1; Luke 1", model.call_args_list[0].args[0])
                mp3s = sorted((work / "dist").glob("*.mp3"))
                self.assertEqual({p.name for p in mp3s}, expected_mp3_names(2027, 1))
                for path in mp3s:
                    self.assertAlmostEqual(two_episode.measure_duration(path), 600, delta=2)
                settings = os.environ | env | dict(line.split("=", 1) for line in
                    (work / "dist" / "week_meta.env").read_text().splitlines())
                subprocess.run([sys.executable, str(ROOT / "src/tag_mp3s.py")], env=settings, check=True)
                from mutagen.id3 import ID3
                self.assertIn("2027", str(ID3(mp3s[0])["TDRC"]))
                self.assertIn(NEW_TITLES[0], str(ID3(mp3s[0])["TIT2"]))
                media = work / "docs" / "media" / "week-2026-12-28"
                media.mkdir(parents=True)
                for path in mp3s:
                    shutil.copy2(path, media)
                rss = work / "docs" / "podcast.xml"
                rss.write_text("<rss><channel><item><guid>legacy-id</guid><title>Previous</title></item></channel></rss>")
                for _ in range(2):
                    subprocess.run([sys.executable, str(ROOT / "src/update_rss.py")], env=settings, check=True)
                items = ET.parse(rss).getroot().findall("channel/item")
                self.assertEqual(len(items), 3)
                for item, title in zip(items[:2], NEW_TITLES):
                    self.assertIn(title, item.findtext("title"))
                    self.assertEqual(item.findtext("link"), BASE + "01?lang=eng")
                self.assertEqual(items[-1].findtext("guid"), "legacy-id")
            finally:
                os.chdir(previous)

    def test_pace_correction_keeps_the_measured_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with (patch.object(two_episode, "tts_mp3_parts", return_value=[b"audio"]),
                  patch.object(two_episode, "encode_audio", side_effect=lambda src, dest, *args: dest.write_bytes(b"audio")) as encode,
                  patch.object(two_episode, "measure_duration", side_effect=[470, 546, 600])):
                two_episode.record_pair([BODY, BODY], folder, 1)
            self.assertAlmostEqual(encode.call_args_list[1].args[2], 470 / 546)
            self.assertEqual(len(list(folder.glob("*.mp3"))), 2)

    def test_second_episode_failure_does_not_release_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with (patch.object(two_episode, "tts_mp3_parts", return_value=[b"audio"]),
                  patch.object(two_episode, "encode_audio", side_effect=lambda src, dest, *args: dest.write_bytes(b"audio")),
                  patch.object(two_episode, "measure_duration", side_effect=[600, 330])):
                with self.assertRaisesRegex(SystemExit, "revise script"):
                    two_episode.record_pair([BODY, BODY], folder, 1)
            self.assertEqual(list(folder.glob("*.mp3")), [])


if __name__ == "__main__":
    unittest.main()
