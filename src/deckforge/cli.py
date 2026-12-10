"""Command-line interface for deckforge."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from pydantic import ValidationError

from deckforge import __version__
from deckforge.governance import GovernanceReport, audit_deck, audit_html, audit_pptx
from deckforge.render_pdf_png import render_pdf, render_pngs, render_pngs_from_pdf
from deckforge.render_pptx import render_pptx
from deckforge.schema import DeckSpec

EXIT_OK = 0
EXIT_INPUT_ERROR = 1
EXIT_GOVERNANCE_FAILED = 2


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip().lower()).strip("_")
    return slug or "deck"


def _print_governance_summary(report: GovernanceReport) -> None:
    verdict = "SHIPPABLE" if report.shippable else "NOT SHIPPABLE"
    mode_label = "strict" if report.strict else "advisory"
    print(f"Governance ({mode_label}): {verdict} | issues: {len(report.issues)}")
    for issue in report.issues:
        tag = issue.severity.upper()
        print(
            f"  [{tag}] slide {issue.slide_index} | {issue.code} ({issue.element}): {issue.message}"
        )


def _cmd_render(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec)
    if not spec_path.exists():
        print(f"Error: spec file not found: {spec_path}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    try:
        deck = DeckSpec.from_file(spec_path)
    except (ValidationError, ValueError, OSError) as exc:
        print(f"Error: invalid deck spec '{spec_path}':\n{exc}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    strict = deck.governance.strict if args.strict is None else args.strict
    report = audit_deck(deck, strict=strict)
    _print_governance_summary(report)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = Path(args.report) if args.report else (out_dir / "governance_report.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")

    if not report.shippable:
        print(
            "Aborted artifact export: deck failed strict governance checks "
            f"(report: {report_path})",
            file=sys.stderr,
        )
        return EXIT_GOVERNANCE_FAILED

    stem = spec_path.stem or _slugify(deck.title)
    requested_formats = {part.strip().lower() for part in args.formats.split(",") if part.strip()}
    unknown = requested_formats - {"pptx", "pdf", "png"}
    if unknown:
        print(
            f"Error: unsupported format(s): {', '.join(sorted(unknown))}. "
            "Valid formats: pptx, pdf, png",
            file=sys.stderr,
        )
        return EXIT_INPUT_ERROR

    written_paths: list[Path] = []
    if "pptx" in requested_formats:
        pptx_file = render_pptx(deck, out_dir / f"{stem}.pptx")
        written_paths.append(pptx_file)

    pdf_file: Path | None = None
    if "pdf" in requested_formats:
        pdf_file = render_pdf(deck, out_dir / f"{stem}.pdf")
        written_paths.append(pdf_file)

    if "png" in requested_formats:
        png_dir = out_dir / "slides"
        if pdf_file is not None:
            png_files = render_pngs_from_pdf(pdf_file, png_dir, scale=args.png_scale)
        else:
            png_files = render_pngs(deck, png_dir, scale=args.png_scale)
        written_paths.extend(png_files)

    print(f"Rendered {len(deck.slides)} slide(s) -> {out_dir}")
    for path in written_paths:
        print(f"  wrote {path}")
    print(f"  wrote {report_path}")
    return EXIT_OK


def _cmd_check(args: argparse.Namespace) -> int:
    target_path = Path(args.target)
    if not target_path.exists():
        print(f"Error: file not found: {target_path}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    suffix = target_path.suffix.lower()
    strict = True if args.strict is None else args.strict

    try:
        if suffix == ".json":
            deck = DeckSpec.from_file(target_path)
            eff_strict = deck.governance.strict if args.strict is None else args.strict
            report = audit_deck(deck, strict=eff_strict)
        elif suffix in (".pptx",):
            report = audit_pptx(target_path, strict=strict)
        elif suffix in (".html", ".htm"):
            report = audit_html(target_path, strict=strict)
        else:
            print(
                f"Error: unsupported target extension '{suffix}'. Expected .json, .pptx, or .html",
                file=sys.stderr,
            )
            return EXIT_INPUT_ERROR
    except (ValidationError, ValueError, OSError) as exc:
        print(f"Error: failed to inspect '{target_path}':\n{exc}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    if args.json:
        print(report.model_dump_json(indent=2))
    else:
        _print_governance_summary(report)

    return EXIT_OK if report.shippable else EXIT_GOVERNANCE_FAILED


def _cmd_schema(args: argparse.Namespace) -> int:
    schema_str = json.dumps(DeckSpec.json_schema(), indent=2) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(schema_str, encoding="utf-8")
        print(f"Wrote JSON Schema to {out_path}")
    else:
        sys.stdout.write(schema_str)
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    """Create the top-level CLI parser."""
    parser = argparse.ArgumentParser(
        prog="deckforge",
        description="Turn a JSON slide spec into PowerPoint, PDF, and PNG with layout governance.",
    )
    parser.add_argument("--version", action="version", version=f"deckforge {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True)

    render_p = subparsers.add_parser(
        "render",
        help="Validate a JSON slide spec, run governance checks, and render PPTX/PDF/PNG.",
    )
    render_p.add_argument("spec", help="Path to input deck JSON file (e.g. examples/board.json)")
    render_p.add_argument(
        "--out",
        required=True,
        help="Output directory for rendered PPTX, PDF, PNGs, and governance report",
    )
    render_p.add_argument(
        "--formats",
        default="pptx,pdf,png",
        help="Comma-separated output formats (default: pptx,pdf,png)",
    )
    render_p.add_argument(
        "--png-scale",
        type=float,
        default=2.0,
        help="PNG rasterization scale factor relative to 960x540pt (default: 2.0 -> 1920x1080)",
    )
    render_p.add_argument(
        "--report",
        default=None,
        help="Custom path for JSON governance report (default: <out>/governance_report.json)",
    )
    strict_group = render_p.add_mutually_exclusive_group()
    strict_group.add_argument(
        "--strict",
        dest="strict",
        action="store_true",
        default=None,
        help="Mark deck not shippable and fail with exit code 2 on any governance issue",
    )
    strict_group.add_argument(
        "--no-strict",
        dest="strict",
        action="store_false",
        help="Downgrade governance failures to warnings and still export rendered files",
    )
    render_p.set_defaults(func=_cmd_render)

    check_p = subparsers.add_parser(
        "check",
        help="Run governance checks on a .json spec, .pptx deck, or .html slide fixture.",
    )
    check_p.add_argument("target", help="Path to .json, .pptx, or .html file")
    check_p.add_argument("--json", action="store_true", help="Print JSON report to stdout")
    check_strict = check_p.add_mutually_exclusive_group()
    check_strict.add_argument("--strict", dest="strict", action="store_true", default=None)
    check_strict.add_argument("--no-strict", dest="strict", action="store_false")
    check_p.set_defaults(func=_cmd_check)

    schema_p = subparsers.add_parser(
        "schema",
        help="Export the DeckSpec JSON Schema.",
    )
    schema_p.add_argument("--out", default=None, help="Optional file path to write JSON Schema")
    schema_p.set_defaults(func=_cmd_schema)

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point returning an integer exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
