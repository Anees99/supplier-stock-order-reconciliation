#!/usr/bin/env python3
"""Render a narrated product walkthrough from the checked-in demo screenshots.

Requirements: system Chromium and FFmpeg. Run from any working directory:
    python scripts/build_demo_video.py
"""
from __future__ import annotations

import html
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCREENSHOTS = ROOT / "docs" / "screenshots"
OUTPUT = ROOT / "docs" / "supplier-reconciliation-walkthrough.mp4"
VOICEOVER = ROOT / "docs" / "supplier-reconciliation-voiceover.wav"
WIDTH, HEIGHT, FPS = 1280, 720, 24
CROSSFADE = 0.35

SCENES = [
    {
        "image": "dashboard-overview.webp",
        "section": "01 / OVERVIEW",
        "title": "Know what needs attention",
        "caption": "See suppliers, products, open exceptions and pending approvals at a glance.",
        "duration": 8.5,
    },
    {
        "image": "product-reconciliation.webp",
        "section": "02 / PRODUCT RECONCILIATION",
        "title": "Compare feed to store",
        "caption": "Supplier availability and cost stay separate from Shopify inventory and retail price.",
        "duration": 8.05,
    },
    {
        "image": "reconciliation-exceptions.webp",
        "section": "03 / EXCEPTIONS",
        "title": "Make mismatches visible",
        "caption": "Exact SKU matching flags an unmatched item for review instead of guessing a mapping.",
        "duration": 3.9,
    },
    {
        "image": "approval-review.webp",
        "section": "04 / APPROVALS",
        "title": "Review before changes",
        "caption": "Inventory proposals stay pending until reviewed. The default path previews in dry-run mode.",
        "duration": 6.35,
    },
]
OUTRO_DURATION = 5.0


def require_tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise SystemExit(f"Required program not found: {name}")
    return path


def scene_html(scene: dict[str, str], index: int) -> str:
    screenshot = SCREENSHOTS / scene["image"]
    if not screenshot.is_file():
        raise FileNotFoundError(screenshot)
    safe = {key: html.escape(str(value)) for key, value in scene.items()}
    img_url = screenshot.as_uri()
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width={WIDTH}, initial-scale=1">
<style>
* {{ box-sizing: border-box; }}
html, body {{ width: {WIDTH}px; height: {HEIGHT}px; margin: 0; overflow: hidden; }}
body {{ font-family: 'Noto Sans', 'DejaVu Sans', Arial, sans-serif; color: #17324a; background: #f3f6f8; }}
.page {{ position: relative; width: 100%; height: 100%; padding: 38px 42px; background: radial-gradient(ellipse at 16% 8%, #ffffff 0%, #f3f6f8 56%, #eaf0f3 100%); }}
.topline {{ position: absolute; top: 41px; left: 66px; color: #536b78; font-size: 14px; font-weight: 700; letter-spacing: 2px; }}
.left {{ position: absolute; left: 66px; top: 150px; width: 316px; }}
.eyebrow {{ color: #13766d; font-weight: 700; font-size: 14px; letter-spacing: 1.5px; margin-bottom: 22px; }}
h1 {{ font-size: 43px; line-height: 1.12; letter-spacing: -1.4px; margin: 0 0 22px; color: #163149; font-weight: 750; }}
.caption {{ color: #506575; font-size: 18px; line-height: 1.55; margin: 0; }}
.rule {{ margin: 28px 0 18px; width: 52px; height: 4px; border-radius: 3px; background: #16796f; }}
.badge {{ display: inline-flex; align-items: center; gap: 9px; border: 1px solid #d7e1e5; border-radius: 20px; padding: 8px 13px; color: #405a68; font-size: 12px; font-weight: 700; letter-spacing: .7px; background: rgba(255,255,255,.75); }}
.dot {{ width: 8px; height: 8px; border-radius: 10px; background: #d59b48; }}
.frame {{ position: absolute; left: 414px; top: 22px; width: 838px; height: 676px; border-radius: 12px; padding: 10px; background: #fff; border: 1px solid #dce4e8; box-shadow: 0 18px 48px rgba(27,54,72,.13); }}
.frame img {{ display: block; width: 100%; height: 100%; object-fit: contain; border-radius: 6px; }}
.footer {{ position: absolute; bottom: 35px; left: 66px; color: #82919a; font-size: 12px; letter-spacing: .4px; }}
</style></head><body><main class="page">
<div class="topline">SUPPLIER RECONCILIATION</div>
<section class="left"><div class="eyebrow">{safe['section']}</div><h1>{safe['title']}</h1><p class="caption">{safe['caption']}</p><div class="rule"></div><div class="badge"><span class="dot"></span>FICTIONAL SAMPLE DATA</div></section>
<div class="frame"><img src="{img_url}" alt="Live dashboard screenshot"></div>
<div class="footer">LOCAL DEMO · SHOPIFY NOT CONNECTED</div>
</main></body></html>"""


def outro_html() -> str:
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width={WIDTH}, initial-scale=1">
<style>
* {{ box-sizing: border-box; }} html, body {{ width:{WIDTH}px;height:{HEIGHT}px;margin:0;overflow:hidden; }}
body {{ font-family:'Noto Sans','DejaVu Sans',Arial,sans-serif;color:#17324a;background:#f3f6f8; }}
main {{ width:100%;height:100%;display:flex;align-items:center;justify-content:center;background:radial-gradient(ellipse at 50% 8%, #fff 0%, #f3f6f8 68%, #eaf0f3 100%); }}
.card {{ width:930px;padding:64px 72px;border:1px solid #dce4e8;border-radius:24px;background:rgba(255,255,255,.88);box-shadow:0 22px 60px rgba(27,54,72,.11);text-align:center; }}
.eyebrow {{ color:#13766d;font-size:14px;letter-spacing:2px;font-weight:700;margin-bottom:22px; }}
h1 {{ margin:0 0 16px;font-size:45px;line-height:1.15;letter-spacing:-1px;color:#163149; }}
p {{ margin:0;color:#536b78;font-size:19px;line-height:1.5; }}
.tags {{ display:flex;justify-content:center;gap:12px;margin-top:32px; }}
.tag {{ padding:10px 15px;border:1px solid #d7e1e5;border-radius:22px;color:#405a68;font-size:13px;font-weight:700;background:#fff; }}
.bottom {{ margin-top:31px;color:#82919a;font-size:12px;letter-spacing:1px; }}
</style></head><body><main><section class="card"><div class="eyebrow">DEMO WALKTHROUGH</div><h1>Supplier Stock &amp; Order Reconciliation</h1><p>Review supplier feeds, reconcile inventory, and route proposed changes for approval.</p><div class="tags"><span class="tag">Fictional sample data</span><span class="tag">Local demo</span><span class="tag">Shopify not connected</span></div><div class="bottom">CSV / XLSX · EXCEPTIONS · APPROVAL-GATED UPDATES</div></section></main></body></html>"""


def render_frame(chromium: str, source: str, target: Path, profile: Path) -> None:
    cmd = [chromium, "--headless", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
           "--disable-dev-shm-usage", "--force-device-scale-factor=1", f"--window-size={WIDTH},{HEIGHT}",
           "--run-all-compositor-stages-before-draw", "--virtual-time-budget=2500",
           f"--user-data-dir={profile}", f"--screenshot={target}", Path(source).as_uri()]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def media_duration(path: Path) -> float:
    result = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)
    ], text=True)
    return float(result.strip())


def main() -> None:
    chromium = require_tool("chromium")
    ffmpeg = require_tool("ffmpeg")
    require_tool("ffprobe")
    if not VOICEOVER.is_file():
        raise SystemExit(f"Required English narration track not found: {VOICEOVER}")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="supplier-recon-video-") as tmp_name:
        tmp = Path(tmp_name)
        frames: list[Path] = []
        with tempfile.TemporaryDirectory(prefix="supplier-recon-chrome-profile-") as profile_name:
            profile = Path(profile_name)
            for index, scene in enumerate(SCENES):
                path = tmp / f"scene-{index:02}.html"
                path.write_text(scene_html(scene, index), encoding="utf-8")
                frame = tmp / f"scene-{index:02}.png"
                render_frame(chromium, str(path), frame, profile / f"profile-{index}")
                frames.append(frame)
            outro = tmp / "outro.html"
            outro.write_text(outro_html(), encoding="utf-8")
            outro_frame = tmp / "scene-04.png"
            render_frame(chromium, str(outro), outro_frame, profile / "profile-outro")
            frames.append(outro_frame)

        durations = [scene["duration"] for scene in SCENES] + [OUTRO_DURATION]
        inputs: list[str] = []
        for frame, duration in zip(frames, durations):
            inputs += ["-loop", "1", "-framerate", str(FPS), "-t", str(duration), "-i", str(frame)]
        filters: list[str] = []
        for idx, duration in enumerate(durations):
            filters.append(
                f"[{idx}:v]zoompan=z='min(zoom+0.00008,1.01)':d=1:s={WIDTH}x{HEIGHT}:fps={FPS},"
                f"trim=duration={duration},setpts=PTS-STARTPTS,format=yuv420p[v{idx}]"
            )
        cumulative = durations[0]
        current = "v0"
        for idx in range(1, len(durations)):
            offset = cumulative - CROSSFADE * idx
            out_label = f"x{idx}"
            filters.append(f"[{current}][v{idx}]xfade=transition=fade:duration={CROSSFADE}:offset={offset:.3f}[{out_label}]")
            current = out_label
            cumulative += durations[idx]
        filters.append(f"[{current}]format=yuv420p[outv]")
        filter_graph = ";".join(filters)
        silent_output = tmp / "walkthrough-silent.mp4"
        cmd = [ffmpeg, "-y", *inputs, "-filter_complex", filter_graph, "-map", "[outv]", "-an",
               "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
               "-r", str(FPS), "-movflags", "+faststart", str(silent_output)]
        subprocess.run(cmd, check=True)

        video_duration = media_duration(silent_output)
        voice_duration = media_duration(VOICEOVER)
        pad_duration = max(0.0, voice_duration - video_duration)
        mix_cmd = [ffmpeg, "-y", "-i", str(silent_output), "-i", str(VOICEOVER),
                   "-map", "0:v:0", "-map", "1:a:0", "-vf",
                   f"tpad=stop_mode=clone:stop_duration={pad_duration:.3f}", "-af", "apad", "-shortest",
                   "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
                   "-r", str(FPS), "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(OUTPUT)]
        subprocess.run(mix_cmd, check=True)

    probe = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=codec_name,width,height,r_frame_rate,duration", "-of", "default=noprint_wrappers=1", str(OUTPUT)
    ], text=True)
    print(f"Created {OUTPUT}")
    print(probe.strip())
    print(f"Audio: clear English voiceover (AAC); transitions: {CROSSFADE:.2f}s crossfades")


if __name__ == "__main__":
    main()
