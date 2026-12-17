"""TrailerCut AI — transcript-driven trailer planning.

Turns a long-form video transcript (SRT) plus an optional scene list
into an auditable trailer plan: scored hook segments, a five-beat
trailer structure, an EDL-style cut list, an ffmpeg render manifest
(commands as data) and re-timed trailer captions.

Honest scope: TrailerCut *plans and selects* cuts. It does not render
video and never fabricates footage; an ffmpeg/GPU backend renders the
final trailer from the emitted manifest.
"""

__version__ = "1.0.0"
__all__ = ["__version__"]
