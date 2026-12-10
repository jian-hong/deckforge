"""Generate README visual assets (before/after PNGs and render workflow GIF)."""

from __future__ import annotations

import io
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from deckforge.cli import main as cli_main

REPO_ROOT = Path(__file__).resolve().parents[1]
ASSETS_DIR = REPO_ROOT / "docs" / "assets"

MONO_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
]
MONO_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
]
SANS_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]


def _load_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _run_cli_capture(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with redirect_stdout(buf), redirect_stderr(buf):
        code = cli_main(argv)
    return code, buf.getvalue()


def _draw_terminal_frame(
    title: str,
    lines: list[tuple[str, tuple[int, int, int]]],
    width: int = 960,
    height: int = 540,
) -> Image.Image:
    img = Image.new("RGB", (width, height), (15, 23, 42))
    draw = ImageDraw.Draw(img)

    # Window title bar
    draw.rectangle((0, 0, width, 40), fill=(30, 41, 59))
    for idx, dot_color in enumerate([(239, 68, 68), (245, 158, 11), (34, 197, 94)]):
        cx = 22 + idx * 20
        draw.ellipse((cx - 6, 14, cx + 6, 26), fill=dot_color)

    header_font = _load_font(SANS_BOLD_CANDIDATES, 15)
    mono_font = _load_font(MONO_FONT_CANDIDATES, 12)
    draw.text((92, 11), title, fill=(226, 232, 240), font=header_font)

    y = 58
    for text, color in lines:
        draw.text((24, y), text, fill=color, font=mono_font)
        y += 22
        if y > height - 28:
            break

    return img


def _draw_slide_showcase_frame(
    slide_png: Path,
    caption: str,
    badge_text: str,
    badge_bg: tuple[int, int, int],
    width: int = 960,
    height: int = 540,
) -> Image.Image:
    canvas = Image.new("RGB", (width, height), (15, 23, 42))
    draw = ImageDraw.Draw(canvas)

    draw.rectangle((0, 0, width, 44), fill=(30, 41, 59))
    header_font = _load_font(SANS_BOLD_CANDIDATES, 15)
    badge_font = _load_font(MONO_BOLD_CANDIDATES, 13)

    draw.text((24, 13), caption, fill=(241, 245, 249), font=header_font)

    badge_w = 210
    draw.rounded_rectangle(
        (width - badge_w - 20, 9, width - 20, 35),
        radius=6,
        fill=badge_bg,
    )
    draw.text((width - badge_w - 8, 14), badge_text, fill=(255, 255, 255), font=badge_font)

    slide_img = Image.open(slide_png).convert("RGB")
    target_h = height - 68
    target_w = round(target_h * (16.0 / 9.0))
    resized = slide_img.resize((target_w, target_h), Image.Resampling.LANCZOS)

    paste_x = (width - target_w) // 2
    paste_y = 54
    draw.rectangle(
        (paste_x - 2, paste_y - 2, paste_x + target_w + 2, paste_y + target_h + 2),
        outline=(71, 85, 105),
        width=2,
    )
    canvas.paste(resized, (paste_x, paste_y))
    return canvas


def generate_assets() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        before_dir = tmp_path / "before"
        strict_dir = tmp_path / "strict_fail"
        after_dir = tmp_path / "out"

        # 1. Run strict check on overflow deck (captures real CLI failure output)
        fail_code, fail_output = _run_cli_capture(
            [
                "render",
                str(REPO_ROOT / "examples" / "board_overflow.json"),
                "--out",
                str(strict_dir),
            ]
        )
        assert fail_code == 2, f"Expected exit code 2, got {fail_code}"

        # 2. Render overflow preview PNG with --no-strict for the Before image
        preview_code, _ = _run_cli_capture(
            [
                "render",
                str(REPO_ROOT / "examples" / "board_overflow.json"),
                "--out",
                str(before_dir),
                "--no-strict",
                "--png-scale",
                "1.25",
            ]
        )
        assert preview_code == 0

        # 3. Render governed board deck (captures real CLI pass output + artifacts)
        pass_code, pass_output = _run_cli_capture(
            [
                "render",
                str(REPO_ROOT / "examples" / "board.json"),
                "--out",
                str(after_dir),
                "--png-scale",
                "1.25",
            ]
        )
        assert pass_code == 0

        # Save crisp 1200x675 before & after slide PNGs
        before_src = Image.open(before_dir / "slides" / "slide_01.png").convert("RGB")
        after_src = Image.open(after_dir / "slides" / "slide_02.png").convert("RGB")

        before_out = ASSETS_DIR / "before_overflow.png"
        after_out = ASSETS_DIR / "after_pass.png"
        before_src.save(before_out, format="PNG", optimize=True)
        after_src.save(after_out, format="PNG", optimize=True)

        # Build animated GIF frames
        frames: list[Image.Image] = []
        durations: list[int] = []

        # Frame 1: Clean deck passing governance and writing PPTX + PDF + PNG
        f2_lines: list[tuple[str, tuple[int, int, int]]] = [
            ("$ deckforge render examples/board.json --out out/", (56, 189, 248)),
            ("", (203, 213, 225)),
        ]
        for raw_line in pass_output.strip().splitlines():
            clean = raw_line.replace(str(REPO_ROOT) + "/", "").replace(str(after_dir), "out")
            color = (74, 222, 128) if "SHIPPABLE" in clean else (226, 232, 240)
            f2_lines.append((clean, color))
        f2_lines.append(("", (203, 213, 225)))
        f2_lines.append(
            ("# Exit code: 0 (native PPTX + vector PDF + 4 PNG slides ready)", (74, 222, 128))
        )
        frames.append(_draw_terminal_frame("deckforge -- render PPTX + PDF + PNG", f2_lines))
        durations.append(2600)

        # Frames 2..5: Rendered slide PNGs
        slide_captions = [
            "out/slides/slide_01.png  (Title + KPI Callouts)",
            "out/slides/slide_02.png  (Action Title + Bullets + Column Chart)",
            "out/slides/slide_03.png  (Callouts + Bullets + Native Table)",
            "out/slides/slide_04.png  (Line Chart + Telemetry Table)",
        ]
        for idx, cap in enumerate(slide_captions, start=1):
            sp = after_dir / "slides" / f"slide_{idx:02d}.png"
            frames.append(
                _draw_slide_showcase_frame(
                    sp,
                    cap,
                    "GOVERNANCE: SHIPPABLE",
                    (15, 118, 110),
                )
            )
            durations.append(1800)

        # Frame 6: Strict governance gate catching broken slide
        f1_lines: list[tuple[str, tuple[int, int, int]]] = [
            ("$ deckforge render examples/board_overflow.json --out out/", (56, 189, 248)),
            ("", (203, 213, 225)),
        ]
        for raw_line in fail_output.strip().splitlines():
            clean = raw_line.replace(str(REPO_ROOT) + "/", "").replace(str(strict_dir), "out")
            if len(clean) > 122:
                clean = clean[:119] + "..."
            is_err = "NOT SHIPPABLE" in clean or "[ERROR]" in clean or "Aborted" in clean
            color = (248, 113, 113) if is_err else (226, 232, 240)
            f1_lines.append((clean, color))
        f1_lines.append(("", (203, 213, 225)))
        f1_lines.append(("# Exit code: 2 (blocked broken deck from shipping)", (251, 191, 36)))
        frames.append(_draw_terminal_frame("deckforge -- strict governance gate", f1_lines))
        durations.append(2600)

        quantized = [
            frame.quantize(colors=128, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
            for frame in frames
        ]
        gif_path = ASSETS_DIR / "demo_render.gif"
        quantized[0].save(
            gif_path,
            save_all=True,
            append_images=quantized[1:],
            duration=durations,
            loop=0,
            optimize=True,
        )
        print(f"Wrote {before_out} ({before_out.stat().st_size} bytes)")
        print(f"Wrote {after_out} ({after_out.stat().st_size} bytes)")
        print(f"Wrote {gif_path} ({gif_path.stat().st_size} bytes)")


if __name__ == "__main__":
    generate_assets()
