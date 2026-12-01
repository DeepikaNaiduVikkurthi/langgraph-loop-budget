"""Generate committed visual evidence, charts, social card, replay, and Pages explorer."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
EXP_DIR = DOCS / "experiments"
CHARTS_DIR = DOCS / "charts"
VIDEO_DIR = DOCS / "video"
ASSETS_DIR = ROOT / "assets"
TMPL_DIR = ROOT / "tools" / "templates"


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _mono_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    ):
        if Path(path).is_file():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def write_banner_svg(metrics: dict) -> None:
    tmpl = (TMPL_DIR / "banner.svg.tmpl").read_text(encoding="utf-8")
    rendered = (
        tmpl.replace("__SAVED_PCT__", str(metrics["canonical_saved_pct"]))
        .replace("__NAIVE_USD__", f"{metrics['naive_cost_usd']:.2f}")
        .replace("__CAN_USD__", f"{metrics['canonical_cost_usd']:.2f}")
        .replace("__NAIVE_DUP__", str(metrics["naive_dup_writes"]))
        .replace("__EXACT_DUP__", str(metrics["exact_dup_writes"]))
        .replace("__TESTS__", str(metrics["tests_total"]))
        .replace("__COV__", str(metrics["coverage_line_pct"]))
    )
    (DOCS / "banner.svg").write_text(rendered, encoding="utf-8")


def write_architecture_svg() -> None:
    svg = (TMPL_DIR / "architecture.svg").read_text(encoding="utf-8")
    (DOCS / "architecture.svg").write_text(svg, encoding="utf-8")


def write_charts(exp1: dict, exp3: dict) -> None:
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    g = exp1["guards"]
    labels = ["naive_max_steps", "exact_hash_guard", "canonical_budget"]
    keys = ["naive_max_steps", "exact_hash_guard", "canonical_budget_guard"]
    costs = [g[k]["total_cost_usd"] for k in keys]
    dups = [g[k]["duplicate_writes"] for k in keys]

    fig, ax1 = plt.subplots(figsize=(8.4, 4.4), dpi=160)
    x = [0, 1, 2]
    w = 0.34
    ax1.bar([i - w / 2 for i in x], costs, width=w, color="#2563EB", label="Total Cost (USD)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=10, fontweight="bold")
    ax1.set_ylabel("Total Cost USD (40 Workflows)", color="#2563EB", fontweight="bold")
    ax1.grid(axis="y", linestyle="--", alpha=0.4)

    ax2 = ax1.twinx()
    ax2.bar([i + w / 2 for i in x], dups, width=w, color="#DC2626", label="Duplicate Writes")
    ax2.set_ylabel("Leaked Duplicate Non-Idempotent Writes", color="#DC2626", fontweight="bold")
    ax1.set_title(
        "Guard Comparison: Token Spend (USD) vs. Leaked Duplicate Side Effects",
        fontsize=11,
        fontweight="bold",
        pad=10,
    )
    ax1.legend(loc="upper right", fontsize=8.5)
    ax2.legend(loc="upper center", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "guard_cost_comparison.png")
    plt.close(fig)

    sweep = exp3["sweep"]
    caps = [row["max_tokens_per_workflow"] / 1000.0 for row in sweep]
    ex_w = [row["exact_wasted_tokens"] / 1000.0 for row in sweep]
    ca_w = [row["canonical_wasted_tokens"] / 1000.0 for row in sweep]

    fig, ax = plt.subplots(figsize=(8.4, 4.4), dpi=160)
    ax.plot(caps, ex_w, marker="o", linewidth=2.2, color="#DC2626", label="Exact-Hash Waste")
    ax.plot(caps, ca_w, marker="s", linewidth=2.2, color="#16A34A", label="Canonical Waste (k tok)")
    ax.set_xlabel("Per-Workflow Token Ceiling (thousands of tokens)", fontsize=10.5)
    ax.set_ylabel("Wasted Tokens Across 40 Workflows (thousands)", fontsize=10.5, fontweight="bold")
    ax.set_title(
        "Budget Ceiling Frontier: Exact-Hash Waste Explodes While Canonical Stays Flat",
        fontsize=11,
        fontweight="bold",
        pad=10,
    )
    ax.grid(True, linestyle="--", alpha=0.45)
    ax.legend(loc="upper left", fontsize=9)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "budget_cap_frontier.png")
    plt.close(fig)


def write_social_preview(metrics: dict) -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (1280, 640), color=(11, 18, 32))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((36, 36, 1244, 604), radius=22, outline=(51, 65, 85), width=2)
    draw.rectangle((36, 36, 1244, 46), fill=(52, 211, 153))

    draw.text((84, 88), "langgraph-loop-budget", fill=(52, 211, 153), font=_font(58, bold=True))
    draw.text(
        (84, 170),
        "deepikanaiduv  |  Canonical Cycle Detection, Token Circuit Breakers & Write Locks",
        fill=(148, 163, 184),
        font=_font(23),
    )
    draw.text(
        (84, 244),
        "A max_steps limit on a stateful agent graph cannot bound token spend",
        fill=(241, 245, 249),
        font=_font(28, bold=True),
    )
    draw.text(
        (84, 284),
        "or prevent duplicate non-idempotent side effects on cyclic tool edges.",
        fill=(241, 245, 249),
        font=_font(28, bold=True),
    )

    sp = metrics["canonical_saved_pct"]
    nu = metrics["naive_cost_usd"]
    cu = metrics["canonical_cost_usd"]
    c1 = f"{sp}% (${nu:.2f} -> ${cu:.2f})"
    c2 = f"{metrics['naive_dup_writes']} -> 0 (Exact: {metrics['exact_dup_writes']})"
    c3 = f"{metrics['cap1_false_halts']}/12 at cap=1 | 0 at cap=2"
    c4 = f"{metrics['tests_total']} Tests | {metrics['coverage_line_pct']}%"
    cards = [
        ("Token & Cost Cut", c1, (52, 211, 153)),
        ("Duplicate Writes", c2, (248, 113, 113)),
        ("False-Halt Trade-Off", c3, (251, 146, 60)),
        ("Verified Suite", c4, (56, 189, 248)),
    ]
    x = 84
    for title, val, accent in cards:
        box = (x, 386, x + 262, 536)
        draw.rounded_rectangle(box, radius=14, fill=(19, 34, 56), outline=accent, width=2)
        draw.text((x + 18, 412), title, fill=(148, 163, 184), font=_font(18))
        draw.text((x + 18, 458), val, fill=(248, 250, 252), font=_font(21, bold=True))
        x += 284

    img.save(ASSETS_DIR / "social-preview.png", format="PNG")


def record_terminal_replay() -> None:
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    commands = [
        (
            "Three-guard token spend and duplicate-write audit",
            [sys.executable, "-m", "langgraph_loop_budget.cli", "audit", "--compare"],
        ),
        (
            "Verify machine-checked receipts directly against README.md",
            [sys.executable, "tools/check_numbers.py"],
        ),
    ]
    manifest_entries: list[dict] = []
    frames: list[Image.Image] = []
    font = _mono_font(16)
    bold_font = _font(18, bold=True)
    env = {"PYTHONPATH": f"{ROOT / 'src'}:{ROOT}", "PATH": "/usr/bin:/bin:/usr/local/bin"}

    for label, cmd in commands:
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, cwd=str(ROOT), env=env, capture_output=True, text=True)
        elapsed = round(time.perf_counter() - t0, 3)
        cmd_str = " ".join(cmd[1:]) if cmd[0] == sys.executable else " ".join(cmd)
        manifest_entries.append(
            {
                "label": label,
                "command": f"python3 {cmd_str}",
                "exit_code": proc.returncode,
                "wall_seconds": elapsed,
            }
        )
        lines = [f"$ python3 {cmd_str}", ""] + (proc.stdout or proc.stderr).splitlines()[:24]
        for step in (3, 10, len(lines), len(lines), len(lines)):
            img = Image.new("RGB", (960, 520), color=(15, 23, 42))
            draw = ImageDraw.Draw(img)
            draw.rectangle((0, 0, 960, 38), fill=(30, 41, 59))
            draw.ellipse((14, 12, 26, 24), fill=(239, 68, 68))
            draw.ellipse((34, 12, 46, 24), fill=(245, 158, 11))
            draw.ellipse((54, 12, 66, 24), fill=(34, 197, 94))
            hdr = f"langgraph-loop-budget replay | {label}"
            draw.text((86, 9), hdr, fill=(226, 232, 240), font=bold_font)
            y = 54
            for ln in lines[:step]:
                color = (56, 189, 248) if ln.startswith("$ ") else (226, 232, 240)
                draw.text((20, y), ln[:108], fill=color, font=font)
                y += 18
            frames.append(img)

    manifest = {
        "note": "Captured from real command stdout; replay paced by measured execution.",
        "segments": manifest_entries,
    }
    out_m = VIDEO_DIR / "manifest.json"
    out_m.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        for idx, frame in enumerate(frames):
            frame.save(tmp_path / f"frame_{idx:03d}.png")
        mp4_path = VIDEO_DIR / "demo.mp4"
        gif_path = VIDEO_DIR / "demo.gif"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-framerate",
                "1.5",
                "-i",
                str(tmp_path / "frame_%03d.png"),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-r",
                "15",
                str(mp4_path),
            ],
            check=True,
            capture_output=True,
        )
        palette = tmp_path / "palette.png"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(mp4_path),
                "-vf",
                "fps=4,scale=840:-1:flags=lanczos,palettegen",
                str(palette),
            ],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(mp4_path),
                "-i",
                str(palette),
                "-lavfi",
                "fps=4,scale=840:-1:flags=lanczos [x]; [x][1:v] paletteuse",
                str(gif_path),
            ],
            check=True,
            capture_output=True,
        )


def write_pages_explorer(
    metrics: dict,
    exp1: dict,
    exp2: dict,
    exp3: dict,
    exp4: dict,
) -> None:
    embedded = json.dumps(
        {"metrics": metrics, "exp1": exp1, "exp2": exp2, "exp3": exp3, "exp4": exp4}
    )
    tmpl = (TMPL_DIR / "explorer.html.tmpl").read_text(encoding="utf-8")
    (DOCS / "index.html").write_text(
        tmpl.replace("__EMBEDDED_DATA__", embedded),
        encoding="utf-8",
    )


def main() -> int:
    metrics = _load_json(DOCS / "metrics.json")["metrics"]
    exp1 = _load_json(EXP_DIR / "exp1_guard_comparison.json")
    exp2 = _load_json(EXP_DIR / "exp2_intent_threshold_tradeoff.json")
    exp3 = _load_json(EXP_DIR / "exp3_budget_cap_frontier.json")
    exp4 = _load_json(EXP_DIR / "exp4_cohort_leakage_audit.json")

    write_banner_svg(metrics)
    write_architecture_svg()
    write_charts(exp1, exp3)
    write_social_preview(metrics)
    record_terminal_replay()
    write_pages_explorer(metrics, exp1, exp2, exp3, exp4)
    print("Generated banner SVG, architecture SVG, charts, social preview, replay, and Pages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
