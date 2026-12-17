"""TrailerCut AI test suite — stdlib unittest, zero dependencies."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trailercut.cli import load_scenes, main
from trailercut.config import TrailerConfig
from trailercut.exporters import (edl_text, ffmpeg_manifest, plan_json,
                                  trailer_captions_srt)
from trailercut.models import Cue, Scene
from trailercut.planner import BEATS, build_plan
from trailercut.scoring import score_cue, score_segments
from trailercut.srt import format_clock, format_timestamp, parse_srt, render_srt

SAMPLE = """1
00:00:04,000 --> 00:00:08,400
MAYA: The lighthouse went dark at midnight, and nobody saw it happen.

2
00:00:15,000 --> 00:00:19,200
ELIAS: Then why is there a secret signal beneath the water?

3
00:00:26,000 --> 00:00:29,600
NOOR: Run! The door is breaking and the storm is coming!
"""


def make_cues(n=40, gap=12.0):
    lines = [
        "Run! The secret door is breaking and the storm is coming now!",
        "Why did Maya hide the key beneath the mirror in the dark?",
        "I promise I will never betray the people I love, never.",
        "The signal whispered a name nobody in the harbour knew.",
        "Grab the map and escape before the fire reaches the boat!",
        "Please remember home, remember mother, remember the truth.",
    ]
    cues = []
    for i in range(n):
        start = 4.0 + i * gap
        cues.append(Cue(index=i + 1, start_s=start, end_s=start + 4.4,
                        text=lines[i % len(lines)], speaker="MAYA"))
    return cues


class TestSrtParsing(unittest.TestCase):
    def test_parses_cues_speakers_and_times(self):
        cues = parse_srt(SAMPLE)
        self.assertEqual(len(cues), 3)
        self.assertEqual(cues[0].speaker, "Maya")
        self.assertAlmostEqual(cues[0].start_s, 4.0)
        self.assertAlmostEqual(cues[0].duration_s, 4.4)
        self.assertNotIn("MAYA:", cues[0].text)

    def test_tolerates_bom_crlf_tags_and_missing_index(self):
        text = ("\ufeff00:00:01,000 --> 00:00:03,500\r\n"
                "<i>Wait — listen to the whisper.</i>\r\n")
        cues = parse_srt(text)
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0].text, "Wait — listen to the whisper.")

    def test_skips_corrupt_and_empty_blocks(self):
        text = SAMPLE + "\nnot a cue at all\n\n9\n00:01:00,000 --> 00:00:59,000\nBackwards.\n"
        self.assertEqual(len(parse_srt(text)), 3)

    def test_empty_input(self):
        self.assertEqual(parse_srt(""), [])

    def test_timestamp_formatting_roundtrip(self):
        self.assertEqual(format_timestamp(3723.456), "01:02:03,456")
        self.assertEqual(format_timestamp(0), "00:00:00,000")
        self.assertEqual(format_clock(125), "02:05")
        with self.assertRaises(ValueError):
            format_timestamp(-1)

    def test_render_srt(self):
        out = render_srt([(0.0, 2.5, "Hello."), (2.5, 5.0, "World?")])
        cues = parse_srt(out)
        self.assertEqual([c.text for c in cues], ["Hello.", "World?"])


class TestScoring(unittest.TestCase):
    def setUp(self):
        self.config = TrailerConfig()

    def test_components_in_unit_range(self):
        cue = make_cues(1)[0]
        comps = score_cue(cue, 600.0, self.config)
        self.assertEqual(set(comps), {"action", "emotion", "mystery",
                                      "density", "punctuation",
                                      "entities", "position"})
        for value in comps.values():
            self.assertGreaterEqual(value, 0.0)
            self.assertLessEqual(value, 1.0)

    def test_hook_line_beats_flat_line(self):
        hook = Cue(1, 100.0, 104.4,
                   "Run! Why is the secret door breaking in the dark?!")
        flat = Cue(2, 100.0, 104.4, "We had tea and then we sat down.")
        segs = score_segments([hook, flat], None, self.config)
        self.assertGreater(segs[0].hook_score, segs[1].hook_score + 10)

    def test_question_and_exclamation_raise_punctuation(self):
        plain = Cue(1, 0.0, 4.0, "The door is open now today")
        excited = Cue(2, 0.0, 4.0, "The door is open now today?!")
        self.assertGreater(
            score_cue(excited, 600, self.config)["punctuation"],
            score_cue(plain, 600, self.config)["punctuation"])

    def test_cut_window_clamped_to_min_max(self):
        short = Cue(1, 100.0, 100.8, "Run now!")
        long = Cue(2, 200.0, 214.0, " ".join(["secret"] * 30))
        segs = score_segments([short, long], None, self.config)
        self.assertGreaterEqual(segs[0].duration_s, self.config.min_cut_s - 1e-6)
        self.assertLessEqual(segs[1].duration_s, self.config.max_cut_s + 1e-6)

    def test_spoiler_flag_final_ten_percent(self):
        cues = make_cues(40, gap=15.0)  # spans ~600s
        segs = score_segments(cues, None, self.config)
        self.assertTrue(segs[-1].spoiler)
        self.assertFalse(segs[0].spoiler)

    def test_scene_assignment(self):
        scenes = [Scene("S01", "Opening", 0, 120), Scene("S02", "Later", 120, 600)]
        segs = score_segments(make_cues(20), scenes, self.config)
        self.assertEqual(segs[0].scene_id, "S01")
        self.assertTrue(any(s.scene_id == "S02" for s in segs))


class TestPlanner(unittest.TestCase):
    def setUp(self):
        self.config = TrailerConfig()
        self.segments = score_segments(make_cues(50), None, self.config)
        self.plan = build_plan(self.segments, self.config, title="Test Film")

    def test_trailer_lands_on_target(self):
        self.assertAlmostEqual(self.plan.trailer_duration_s, 60.0, delta=0.6)

    def test_beat_order_and_title_card_last(self):
        beats = [c.beat for c in self.plan.cuts]
        self.assertEqual(beats[0], "cold_open")
        self.assertEqual(beats[-1], "title_card")
        order = [b for b, _, _ in BEATS] + ["title_card"]
        self.assertEqual(beats, sorted(beats, key=order.index))

    def test_cuts_do_not_overlap_in_source(self):
        spans = sorted((c.source_start_s, c.source_end_s)
                       for c in self.plan.cuts if c.source_start_s is not None)
        for (_, end_a), (start_b, _) in zip(spans, spans[1:]):
            self.assertLessEqual(end_a, start_b + 1e-9)

    def test_spoiler_guard_excludes_reveal_zone(self):
        source_end = self.plan.source_duration_s
        for cut in self.plan.cuts:
            if cut.source_start_s is not None:
                self.assertLess(cut.source_start_s, source_end * 0.90)
        self.assertGreater(self.plan.excluded_spoilers, 0)

    def test_allow_spoilers_opens_reveal_zone(self):
        config = TrailerConfig(allow_spoilers=True)
        plan = build_plan(self.segments, config, title="T")
        self.assertEqual(plan.excluded_spoilers, 0)

    def test_trailer_timeline_is_contiguous(self):
        t = 0.0
        for cut in self.plan.cuts:
            self.assertAlmostEqual(cut.trailer_start_s, t, places=3)
            t = cut.trailer_end_s

    def test_empty_segments_rejected(self):
        with self.assertRaises(ValueError):
            build_plan([], self.config)

    def test_shorter_target_gives_shorter_trailer(self):
        config = TrailerConfig(target_duration_s=30.0)
        plan = build_plan(self.segments, config, title="T")
        self.assertLessEqual(plan.trailer_duration_s, 30.6)
        self.assertGreater(plan.trailer_duration_s, 24.0)


class TestConfig(unittest.TestCase):
    def test_defaults_valid(self):
        TrailerConfig().validate()

    def test_invalid_values_rejected(self):
        for kwargs in ({"target_duration_s": 0},
                       {"min_cut_s": 9, "max_cut_s": 4},
                       {"spoiler_fraction": 1.5},
                       {"title_card_s": 90}):
            with self.assertRaises(ValueError):
                TrailerConfig(**kwargs).validate()

    def test_from_dict_merges_weights_and_rejects_unknown(self):
        cfg = TrailerConfig.from_dict({"target_duration_s": 45,
                                       "weights": {"action": 0.5}})
        self.assertEqual(cfg.target_duration_s, 45)
        self.assertEqual(cfg.weights["action"], 0.5)
        self.assertIn("mystery", cfg.weights)
        with self.assertRaises(ValueError):
            TrailerConfig.from_dict({"nope": 1})
        with self.assertRaises(ValueError):
            TrailerConfig.from_dict({"weights": {"nope": 1}})

    def test_normalised_weights_sum_to_one(self):
        cfg = TrailerConfig.from_dict({"weights": {"action": 2.0}})
        self.assertAlmostEqual(sum(cfg.normalised_weights.values()), 1.0)


class TestExportersAndCli(unittest.TestCase):
    def setUp(self):
        self.config = TrailerConfig()
        segments = score_segments(make_cues(50), None, self.config)
        self.plan = build_plan(segments, self.config, title="Test Film")

    def test_plan_json_structure(self):
        data = json.loads(plan_json(self.plan))
        self.assertEqual(data["title"], "Test Film")
        self.assertAlmostEqual(data["trailer_duration_s"], 60.0, delta=0.6)
        self.assertEqual(data["cuts"][-1]["beat"], "title_card")
        self.assertGreater(data["compression_ratio"], 5)

    def test_edl_lists_every_cut(self):
        edl = edl_text(self.plan)
        for beat in ("cold_open", "setup", "escalation",
                     "climax_tease", "title_card"):
            self.assertIn(beat, edl)

    def test_ffmpeg_manifest_is_data_with_concat(self):
        manifest = ffmpeg_manifest(self.plan, source_name="film.mp4")
        commands = [c["command"] for c in manifest["cuts"]
                    if c["kind"] == "source_cut"]
        self.assertTrue(all(cmd.startswith("ffmpeg -y -ss") for cmd in commands))
        self.assertIn("film.mp4", commands[0])
        self.assertIn("concat", manifest["concat_command"])
        title_cards = [c for c in manifest["cuts"] if c["kind"] == "title_card"]
        self.assertEqual(len(title_cards), 1)

    def test_trailer_captions_retimed_from_zero(self):
        cues = parse_srt(trailer_captions_srt(self.plan))
        self.assertAlmostEqual(cues[0].start_s, 0.0)
        self.assertEqual(len(cues), len(self.plan.cuts) - 1)  # no title card
        for a, b in zip(cues, cues[1:]):
            self.assertAlmostEqual(a.end_s, b.start_s, places=3)

    def test_cli_plan_writes_all_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            srt = Path(tmp) / "film.srt"
            blocks = []
            for cue in make_cues(50):
                blocks.append(
                    f"{cue.index}\n{format_timestamp(cue.start_s)} --> "
                    f"{format_timestamp(cue.end_s)}\nMAYA: {cue.text}")
            srt.write_text("\n\n".join(blocks), encoding="utf-8")
            out = Path(tmp) / "out"
            rc = main(["plan", "--srt", str(srt), "--title", "Test Film",
                       "--out-dir", str(out)])
            self.assertEqual(rc, 0)
            for name in ("trailer_plan.json", "cut_list.edl.txt",
                         "ffmpeg_manifest.json", "trailer_captions.srt"):
                self.assertTrue((out / name).is_file(), name)

    def test_cli_score_and_bad_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            srt = Path(tmp) / "film.srt"
            srt.write_text(SAMPLE, encoding="utf-8")
            self.assertEqual(main(["score", "--srt", str(srt), "--top", "2"]), 0)
            self.assertEqual(
                main(["plan", "--srt", str(Path(tmp) / "missing.srt")]), 2)

    def test_load_scenes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scenes.json"
            path.write_text(json.dumps(
                [{"scene_id": "S01", "title": "Open",
                  "start_s": 0, "end_s": 60}]), encoding="utf-8")
            scenes = load_scenes(path)
            self.assertEqual(scenes[0].scene_id, "S01")
            self.assertTrue(scenes[0].contains(30))
        self.assertEqual(load_scenes(None), [])


if __name__ == "__main__":
    unittest.main()
