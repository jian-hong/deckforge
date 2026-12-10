"""Command-line interface for deckforge."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from pydantic import ValidationError

from deckforge import __version__
from deckforge.diff_specs import diff_deck_files, format_deck_diff, write_diff_json
from deckforge.fix_hints import format_fix_report, issues_with_hints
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


def _audit_json_deck(target_path: Path, strict: bool | None) -> GovernanceReport:
    deck = DeckSpec.from_file(target_path)
    effective_strict = deck.governance.strict if strict is None else strict
    return audit_deck(deck, strict=effective_strict)


def _cmd_fix(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec)
    if not spec_path.exists():
        print(f"Error: spec file not found: {spec_path}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    try:
        report = _audit_json_deck(spec_path, args.strict)
    except (ValidationError, ValueError, OSError) as exc:
        print(f"Error: invalid deck spec '{spec_path}':\n{exc}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    out_path = Path(args.out) if args.out else None
    if args.json:
        payload = {
            "report": report.model_dump(),
            "suggested_fixes": issues_with_hints(report.issues),
        }
        rendered = json.dumps(payload, indent=2) + "\n"
        if out_path:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(rendered, encoding="utf-8")
            print(f"Wrote fix report to {out_path}")
        else:
            sys.stdout.write(rendered)
    else:
        rendered = format_fix_report(report)
        if out_path:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(rendered, encoding="utf-8")
            print(f"Wrote fix report to {out_path}")
        else:
            sys.stdout.write(rendered)

    if not args.json:
        _print_governance_summary(report)

    return EXIT_OK if report.shippable else EXIT_GOVERNANCE_FAILED


def _cmd_diff(args: argparse.Namespace) -> int:
    before_path = Path(args.before)
    after_path = Path(args.after)
    for label, path in (("before", before_path), ("after", after_path)):
        if not path.exists():
            print(f"Error: {label} deck file not found: {path}", file=sys.stderr)
            return EXIT_INPUT_ERROR

    try:
        summary = diff_deck_files(before_path, after_path)
    except (ValidationError, ValueError, OSError) as exc:
        print(f"Error: failed to diff deck specs:\n{exc}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    if args.json:
        payload = json.dumps(summary.to_dict(), indent=2) + "\n"
        if args.out:
            out_path = Path(args.out)
            write_diff_json(summary, out_path)
            print(f"Wrote diff JSON to {out_path}")
        else:
            sys.stdout.write(payload)
    else:
        sys.stdout.write(format_deck_diff(summary))
        if args.out:
            out_path = Path(args.out)
            write_diff_json(summary, out_path)
            print(f"Wrote diff JSON to {out_path}")

    return EXIT_OK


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

    fix_p = subparsers.add_parser(
        "fix",
        help="Run governance checks and print remediation hints without rendering slides.",
    )
    fix_p.add_argument("spec", help="Path to input deck JSON file")
    fix_p.add_argument(
        "--out",
        default=None,
        help="Optional path to write the fix report (text or JSON)",
    )
    fix_p.add_argument("--json", action="store_true", help="Emit structured JSON with hints")
    fix_strict = fix_p.add_mutually_exclusive_group()
    fix_strict.add_argument("--strict", dest="strict", action="store_true", default=None)
    fix_strict.add_argument("--no-strict", dest="strict", action="store_false")
    fix_p.set_defaults(func=_cmd_fix)

    diff_p = subparsers.add_parser(
        "diff",
        help="Compare two deck JSON specs (slide ids, titles, callout metrics).",
    )
    diff_p.add_argument("before", help="Path to the baseline deck JSON")
    diff_p.add_argument("after", help="Path to the revised deck JSON")
    diff_p.add_argument("--json", action="store_true", help="Print diff summary as JSON")
    diff_p.add_argument("--out", default=None, help="Optional path to write JSON diff")
    diff_p.set_defaults(func=_cmd_diff)

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point returning an integer exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
