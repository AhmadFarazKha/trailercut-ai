# TrailerCut AI

**Transcript-driven trailer planning for long-form video** — pure Python standard library, zero runtime dependencies, Python 3.10+.

TrailerCut AI takes a long-form video transcript (SRT) plus an optional scene list and produces an auditable trailer plan: every dialogue segment is scored for hook strength, the strongest non-overlapping cuts are assembled into a five-beat trailer structure (cold open → setup → escalation → climax tease → title card) at a target duration, a spoiler guard keeps the final reveal zone out of the trailer, and the result is exported as plan JSON, an EDL-style cut list, an ffmpeg render manifest (commands as data) and re-timed trailer captions.

> **Honest scope:** TrailerCut *plans and selects* cuts and emits render manifests. It does not render video and never fabricates footage — an ffmpeg/GPU backend renders the final trailer from the emitted manifest against your real source file.

> Built by **Ahmad Faraz Khan**, Senior Full-Stack AI Engineer, based in Islamabad, Pakistan, working with teams in Rawalpindi, across Pakistan, and remote worldwide.

![Storyboard chart](outputs/storyboard_chart.png)

![CLI output](outputs/cli_output.png)

## The problem

Cutting a 60-second trailer from a long film, course, podcast or webinar is mostly *search*: an editor scrubs hours of footage hunting for the ten lines that carry the story — the hook, the stakes, the question the audience must stay to answer. AI video tools usually attack this by generating new footage or by black-box "highlight" scores nobody can audit, and both happily include the ending reveal that spoils the film.

TrailerCut AI attacks the planning layer instead, deterministically:

- **Transparent hook scoring** — action / emotion / mystery lexicons, dialogue density, question/exclamation delivery, named-entity-ish capitalisation and narrative-position weighting. Every component is in the output JSON, so an editor can see *why* a line scored 67.8 instead of trusting a black box.
- **Beat-sheet assembly** — cuts are chosen per beat with position-aware ranking (setup from the opening act, climax tease from the third act), hard non-overlap in source time, min/max cut lengths, a quality floor so weak lines never pad the trailer, and an editorial trim so the plan lands on the target duration.
- **Spoiler guard** — the final 10% of the source (configurable) is excluded by default; `--allow-spoilers` opens it deliberately, never accidentally.
- **Editor-ready exports** — plan JSON, EDL cut list, ffmpeg manifest with per-cut trim commands plus concat, and trailer captions re-timed onto the trailer timeline.

## Features

| Area | What it does |
|---|---|
| SRT parser | BOM/CRLF tolerant, strips HTML-style tags, extracts `SPEAKER:` prefixes, skips corrupt blocks instead of crashing |
| Hook scoring | 7 inspectable components (action, emotion, mystery, density, punctuation, entities, position), saturating lexicon hits so keyword stuffing does not win, calibrated 0–100 editorial scale |
| Beat planner | Cold open, setup, escalation, climax tease, title card; position-fit ranking; non-overlapping cuts; quality floor; final-cut trim to target |
| Spoiler guard | Final `spoiler_fraction` (default 10%) excluded unless explicitly allowed; excluded count reported |
| Policy config | JSON config for target duration, cut lengths, title card, spoiler fraction and scoring weights, with validation |
| Exports | `trailer_plan.json`, `cut_list.edl.txt`, `ffmpeg_manifest.json` (commands as data), `trailer_captions.srt` |
| CLI | `trailercut plan` and `trailercut score` (rank segments by hook score) |
| Demo | Original fictional sample film, storyboard/timeline chart, CLI screenshot, measured numbers |

## Architecture

```mermaid
flowchart TD
    A["Transcript .srt<br/>+ optional scenes .json"] --> B["SRT parser<br/>cues · speakers · timestamps"]
    B --> C["Hook scoring<br/>action · emotion · mystery lexicons<br/>density · punctuation · entities · position"]
    C --> D["Spoiler guard<br/>final 10% reveal zone excluded"]
    D --> E["Beat-sheet planner<br/>cold open → setup → escalation<br/>→ climax tease → title card"]
    E --> F["trailer_plan.json"]
    E --> G["cut_list.edl.txt"]
    E --> H["ffmpeg_manifest.json<br/>commands as data"]
    E --> I["trailer_captions.srt<br/>re-timed"]
    H --> J["ffmpeg / GPU render backend<br/>(renders final trailer)"]
```

## Measured results (bundled sample)

Sample: *The Glass Meridian*, an original fictional film transcript written for this project (54 cues, 10 scenes, 10:01 source). Numbers below are from `outputs/measured.json`, produced by `scripts/run_demo.py` on this machine.

| Metric | Measured |
|---|---|
| Transcript cues scored | 54 |
| Scenes | 10 |
| Source duration | 600.7 s (10:01) |
| Target trailer | 60 s |
| Planned trailer | **60.0 s** |
| Dialogue cuts selected | 10 (+ title card = 11 cuts) |
| Mean hook score of selected cuts | 64.9 / 100 |
| Top hook score (non-spoiler) | 67.8 / 100 |
| Spoiler-zone segments excluded | 5 |
| Compression ratio | 10.0× |
| Scoring + planning runtime | under 100 ms (exact value in `measured.json`) |
| Runtime dependencies | 0 |
| Tests | 31 passing (`python -m unittest discover -s tests`) |

Selected beat sheet: cold open *"Grab the logbook, grab the key, and do not look back!"* (67.8) → 2 setup cuts → 5 escalation cuts → 2 climax-tease cuts → title card. Full cut list in `outputs/cut_list.edl.txt`.

## Setup

Requires Python 3.10+. The package itself has **zero runtime dependencies**; `matplotlib` and `Pillow` are only needed to regenerate the demo chart/CLI images.

### Linux / macOS

```bash
git clone https://github.com/AhmadFarazKha/trailercut-ai.git
cd trailercut-ai
python3 -m trailercut plan \
  --srt examples/glass_meridian_transcript.srt \
  --scenes examples/glass_meridian_scenes.json \
  --config examples/policy.json \
  --title "The Glass Meridian" \
  --source glass_meridian.mp4 \
  --out-dir outputs
```

### Windows (PowerShell)

```powershell
git clone https://github.com/AhmadFarazKha/trailercut-ai.git
cd trailercut-ai
py -m trailercut plan `
  --srt examples\glass_meridian_transcript.srt `
  --scenes examples\glass_meridian_scenes.json `
  --config examples\policy.json `
  --title "The Glass Meridian" `
  --source glass_meridian.mp4 `
  --out-dir outputs
```

### Demo images + measured numbers (optional)

```bash
pip install matplotlib Pillow   # demo only, not a runtime dependency
python3 scripts/run_demo.py
```

Windows PowerShell: `py -m pip install matplotlib Pillow` then `py scripts\run_demo.py`.

### Tests

```bash
python3 -m unittest discover -s tests -v
```

## Usage

```bash
# Build a 60s trailer plan
python3 -m trailercut plan --srt film.srt --scenes scenes.json \
  --title "My Film" --source film.mp4 --out-dir outputs

# A 30s teaser instead
python3 -m trailercut plan --srt film.srt --target 30 --title "My Film"

# Rank the strongest hook lines without planning
python3 -m trailercut score --srt film.srt --scenes scenes.json --top 15

# Deliberately allow reveal-zone cuts
python3 -m trailercut plan --srt film.srt --allow-spoilers
```

Policy/config JSON (`examples/policy.json`):

```json
{
  "target_duration_s": 60,
  "min_cut_s": 2.5,
  "max_cut_s": 8.0,
  "title_card_s": 3.0,
  "spoiler_fraction": 0.10,
  "allow_spoilers": false,
  "weights": {"action": 0.22, "emotion": 0.20, "mystery": 0.22}
}
```

Rendering the final trailer (your machine, your footage): review `outputs/ffmpeg_manifest.json`, run its per-cut trim commands against the source file, generate the title card in your design tool, then run the concat command. TrailerCut never executes these commands itself.

## Project structure

```
trailercut-ai/
├── trailercut/        # package: srt, scoring, planner, exporters, config, cli
├── tests/             # 31 stdlib unittest tests
├── examples/          # sample transcript, scenes, policy config
├── scripts/run_demo.py
├── outputs/           # plan, EDL, manifest, captions, chart, CLI shot, measured.json
├── pyproject.toml
└── README.md
```

## Limitations (read this)

- **Planning, not rendering.** No video is produced; the ffmpeg manifest is data for a render backend or editor. There is no fake footage anywhere in this project.
- **Heuristic scoring, not a learned model.** Lexicons are English-first and genre-flavoured (thriller/drama). Sarcasm, visual-only beats, music cues and silent reaction shots are invisible to a transcript-only planner — pair it with shot detection for production use.
- **Dialogue-centric cuts.** Cut windows pad around subtitle cues; they do not respect shot boundaries, so an editor should nudge in/out points to the nearest cut.
- **Spoiler guard is positional.** It assumes reveals live in the final fraction of runtime; a mid-film twist needs a manual exclusion list (roadmap).
- Hook scores are a calibrated editorial scale for ranking within one transcript, not a cross-film quality metric.

## Roadmap

- Shot-boundary snapping via scene-cut detection input
- Manual include/exclude cue lists and per-beat duration overrides
- Multilingual lexicons (Urdu/Hindi romanised dialogue first)
- Optional embedding-based semantic hook scoring behind the same explainable interface
- Direct NLE export (Premiere/FCPXML) alongside EDL

## Credits and licenses

- Sample film *The Glass Meridian* — original fictional transcript and scenes written for this project; any resemblance to real films is coincidental.
- Demo chart rendered with [matplotlib](https://matplotlib.org) (PSF-based license) and CLI image with [Pillow](https://python-pillow.org) (HPND license); neither is a runtime dependency.
- ffmpeg commands in the manifest target [FFmpeg](https://ffmpeg.org) (LGPL/GPL depending on build); FFmpeg is not bundled.
- This project is released under the MIT License — see [LICENSE](LICENSE).

## Author

**Ahmad Faraz Khan** — Senior Full-Stack AI Engineer specialising in generative AI, AI video tools, computer vision, LLM/RAG systems and production ML. Based in Islamabad, Pakistan, collaborating with teams in Rawalpindi and across Pakistan, and open to remote roles worldwide.

GitHub: https://github.com/AhmadFarazKha/trailercut-ai
