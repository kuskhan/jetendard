"""Command-line interface for Jetendard."""

from __future__ import annotations

import argparse
import logging
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from fontTools.ttLib import TTFont

from jetendard.builder import (
    DEFAULT_KOREAN_SCALE,
    DEFAULT_VARIANTS,
    DEFAULT_WEIGHTS,
    SUPPORTED_STYLES,
    SUPPORTED_WEIGHTS,
    FontVariant,
    get_variants_by_names,
    get_variants_by_weights_and_styles,
    merge_fonts,
)

logger = logging.getLogger(__name__)


def package_version() -> str | None:
    """Return the installed Jetendard package version, if available."""
    try:
        return version("jetendard")
    except PackageNotFoundError:
        return None


def family_file_stem(family_name: str) -> str:
    """Return the output filename stem for a family name."""
    return "".join(family_name.split())


def write_css(output_web_dir: Path, family_name: str, variants: list[FontVariant]) -> Path:
    """Generate @font-face rules for compiled web fonts."""
    css_content: list[str] = []
    stem = family_file_stem(family_name)
    for variant in variants:
        font_filename = f"{stem}-{variant.output_suffix}.woff2"
        css_content.append(
            "\n".join(
                [
                    "@font-face {",
                    f"  font-family: '{family_name}';",
                    f"  src: url('./{font_filename}') format('woff2');",
                    f"  font-weight: {variant.css_weight};",
                    f"  font-style: {variant.style};",
                    "  font-display: swap;",
                    "}",
                    "",
                ]
            )
        )

    css_path = output_web_dir / f"{stem.lower()}.css"
    css_path.write_text("\n".join(css_content), encoding="utf-8")
    logger.info("Wrote web font CSS to %s", css_path)
    return css_path


def build_parser() -> argparse.ArgumentParser:
    """Build the Jetendard CLI parser."""
    parser = argparse.ArgumentParser(
        description=(
            "Build Jetendard from ligature-enabled JetBrainsMono Nerd Font Mono "
            "and Pretendard Korean glyphs."
        )
    )
    parser.add_argument(
        "--latin-dir",
        default="upstream/jetbrainsmono",
        help="Directory containing JetBrainsMonoNerdFontMono TTF files.",
    )
    parser.add_argument(
        "--cjk-dir",
        default="upstream/pretendard",
        help="Directory containing Pretendard TTF files.",
    )
    parser.add_argument(
        "--output-dir",
        default="fonts",
        help="Directory to save generated fonts.",
    )
    parser.add_argument(
        "--family-name",
        default="Jetendard",
        help="Generated font family name.",
    )
    parser.add_argument(
        "--font-version",
        default=package_version(),
        help=(
            "Version stamped into head.fontRevision and name ID 5, as MAJOR.MINOR.PATCH "
            "(default: the installed jetendard package version)."
        ),
    )
    parser.add_argument(
        "--korean-scale",
        "--scale",
        dest="korean_scale",
        type=float,
        default=DEFAULT_KOREAN_SCALE,
        help=(
            "Visual scale factor for Korean/CJK glyphs after UPM normalization "
            f"(default: {DEFAULT_KOREAN_SCALE})."
        ),
    )
    parser.add_argument(
        "--weights",
        nargs="+",
        default=None,
        help=(
            "Weights to generate. With no --styles, this builds upright variants only. "
            f"Supported: {', '.join(SUPPORTED_WEIGHTS)}."
        ),
    )
    parser.add_argument(
        "--styles",
        nargs="+",
        default=None,
        choices=SUPPORTED_STYLES,
        help="Styles to generate with --weights, or across all weights when --weights is omitted.",
    )
    parser.add_argument(
        "--variants",
        nargs="+",
        default=None,
        help=(
            "Explicit output variants to generate, for example Regular Italic BoldItalic. "
            "Cannot be combined with --weights or --styles."
        ),
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Build the full 16-variant Jetendard coverage matrix.",
    )
    parser.add_argument(
        "--korean-italic-mode",
        choices=("upright",),
        default="upright",
        help=("Korean/CJK glyph policy for italic variants. Currently only upright is supported."),
    )
    return parser


def dedupe_preserving_order(values: list[str]) -> list[str]:
    """Remove duplicates while preserving user-specified order."""
    deduped: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value in seen:
            continue
        deduped.append(value)
        seen.add(value)
    return deduped


def validate_weights(weights: list[str]) -> list[str]:
    """Validate requested weight names."""
    deduped = dedupe_preserving_order(weights)
    unsupported = [weight for weight in deduped if weight not in SUPPORTED_WEIGHTS]
    if unsupported:
        supported = ", ".join(SUPPORTED_WEIGHTS)
        msg = f"Unsupported weight(s): {', '.join(unsupported)}. Supported: {supported}"
        raise ValueError(msg)
    return deduped


def validate_styles(styles: list[str]) -> list[str]:
    """Validate requested style names."""
    deduped = dedupe_preserving_order(styles)
    unsupported = [style for style in deduped if style not in SUPPORTED_STYLES]
    if unsupported:
        supported = ", ".join(SUPPORTED_STYLES)
        msg = f"Unsupported style(s): {', '.join(unsupported)}. Supported: {supported}"
        raise ValueError(msg)
    return deduped


def select_variants(
    *,
    all_variants: bool = False,
    variant_names: list[str] | None = None,
    weights: list[str] | None = None,
    styles: list[str] | None = None,
) -> list[FontVariant]:
    """Resolve CLI selectors to build variants."""
    if all_variants and (variant_names or weights or styles):
        msg = "--all cannot be combined with --variants, --weights, or --styles"
        raise ValueError(msg)
    if variant_names and (weights or styles):
        msg = "--variants cannot be combined with --weights or --styles"
        raise ValueError(msg)

    if all_variants or (variant_names is None and weights is None and styles is None):
        return list(DEFAULT_VARIANTS)

    if variant_names:
        return get_variants_by_names(variant_names)

    selected_weights = validate_weights(weights if weights is not None else list(DEFAULT_WEIGHTS))
    selected_styles = validate_styles(styles if styles is not None else ["normal"])
    return get_variants_by_weights_and_styles(selected_weights, selected_styles)


def main(argv: list[str] | None = None) -> int:
    """Run the Jetendard build."""
    parser = build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

    try:
        variants = select_variants(
            all_variants=args.all,
            variant_names=args.variants,
            weights=args.weights,
            styles=args.styles,
        )
    except ValueError as exc:
        parser.error(str(exc))

    latin_dir = Path(args.latin_dir)
    cjk_dir = Path(args.cjk_dir)
    base_output_dir = Path(args.output_dir)
    ttf_dir = base_output_dir / "ttf"
    otf_dir = base_output_dir / "otf"
    web_dir = base_output_dir / "webfont"

    ttf_dir.mkdir(parents=True, exist_ok=True)
    otf_dir.mkdir(parents=True, exist_ok=True)
    web_dir.mkdir(parents=True, exist_ok=True)

    stem = family_file_stem(args.family_name)
    logger.info(
        "Starting Jetendard build for variants: %s",
        ", ".join(variant.output_suffix for variant in variants),
    )

    for variant in variants:
        latin_path = latin_dir / variant.latin_filename
        cjk_path = cjk_dir / f"Pretendard-{variant.cjk_weight_name}.ttf"
        output_path_ttf = ttf_dir / f"{stem}-{variant.output_suffix}.ttf"
        output_path_otf = otf_dir / f"{stem}-{variant.output_suffix}.otf"
        output_path_woff2 = web_dir / f"{stem}-{variant.output_suffix}.woff2"

        if not latin_path.exists():
            logger.error("Latin font file not found: %s", latin_path)
            logger.error("Run `make download` to fetch JetBrainsMonoNerdFontMono files.")
            return 1
        if not cjk_path.exists():
            logger.error("CJK font file not found: %s", cjk_path)
            logger.error("Run `make download` to fetch Pretendard files.")
            return 1

        try:
            stats = merge_fonts(
                latin_path=latin_path,
                cjk_path=cjk_path,
                output_path=output_path_ttf,
                family_name=args.family_name,
                subfamily_name=variant.subfamily_name,
                korean_scale=args.korean_scale,
                typographic_subfamily_name=variant.typographic_subfamily_name,
                legacy_family_name=variant.legacy_family_name(args.family_name),
                is_italic=variant.is_italic,
                is_bold=variant.is_bold,
                css_weight=variant.css_weight,
                font_version=args.font_version,
            )
            logger.info(
                "%s: copied=%d capped=%d latin_advance=%d korean_advance=%d",
                variant.output_suffix,
                stats.copied_count,
                stats.capped_count,
                stats.latin_advance,
                stats.korean_advance,
            )

            logger.info("Saving OTF-compatible output: %s", output_path_otf)
            otf_font = TTFont(str(output_path_ttf))
            otf_font.save(str(output_path_otf))
            TTFont(str(output_path_otf)).close()
            otf_font.close()

            logger.info("Converting to WOFF2: %s", output_path_woff2)
            web_font = TTFont(str(output_path_ttf))
            web_font.flavor = "woff2"
            web_font.save(str(output_path_woff2))
            web_font.close()
        except Exception:
            logger.exception("Failed to build variant %s", variant.output_suffix)
            return 1

    write_css(web_dir, args.family_name, variants)
    logger.info("All requested Jetendard variants built successfully")
    return 0


if __name__ == "__main__":
    sys.exit(main())
