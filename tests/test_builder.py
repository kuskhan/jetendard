"""Unit tests for Jetendard builder logic."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable

from jetendard.builder import (
    DEFAULT_VARIANTS,
    calculate_fitted_transform,
    calculate_korean_target_width,
    collect_cjk_codepoints,
    derive_latin_advance,
    enforce_monospace_flags,
    font_revision_from_version,
    get_variants_by_names,
    is_cjk,
    make_font_variant,
    merge_fonts,
    set_font_version,
    update_font_names,
    update_style_metadata,
)


class DummyPanose:
    """Minimal Panose object for fixed-pitch flag tests."""

    bProportion = 0


def make_width_font(widths: dict[str, int]) -> TTFont:
    """Create a minimal font with cmap and hmtx tables for metric tests."""
    font = TTFont()
    cmap = newTable("cmap")
    cmap.tableVersion = 0
    subtable = CmapSubtable.newSubtable(4)
    subtable.platformID = 3
    subtable.platEncID = 1
    subtable.language = 0
    subtable.cmap = {ord(char): char for char in widths}
    cmap.tables = [subtable]
    font["cmap"] = cmap

    hmtx = newTable("hmtx")
    hmtx.metrics = {char: (width, 0) for char, width in widths.items()}
    font["hmtx"] = hmtx
    return font


def make_name_font() -> TTFont:
    """Create a minimal font with name and head tables."""
    font = TTFont()
    name = newTable("name")
    name.names = []
    font["name"] = name
    head = newTable("head")
    head.fontRevision = 1.0
    font["head"] = head
    return font


def make_style_font() -> TTFont:
    """Create a minimal font with head and OS/2 tables."""
    font = TTFont()
    head = newTable("head")
    head.macStyle = 0
    font["head"] = head
    os2 = newTable("OS/2")
    os2.fsSelection = 1 << 6
    os2.usWeightClass = 400
    font["OS/2"] = os2
    return font


def test_default_variants_cover_full_matrix() -> None:
    suffixes = [variant.output_suffix for variant in DEFAULT_VARIANTS]

    assert len(DEFAULT_VARIANTS) == 16
    assert suffixes == [
        "Thin",
        "ThinItalic",
        "ExtraLight",
        "ExtraLightItalic",
        "Light",
        "LightItalic",
        "Regular",
        "Italic",
        "Medium",
        "MediumItalic",
        "SemiBold",
        "SemiBoldItalic",
        "Bold",
        "BoldItalic",
        "ExtraBold",
        "ExtraBoldItalic",
    ]


def test_regular_italic_variant_uses_special_source_filename() -> None:
    variant = make_font_variant("Regular", "italic")

    assert variant.output_suffix == "Italic"
    assert variant.subfamily_name == "Italic"
    assert variant.latin_filename == "JetBrainsMonoNerdFontMono-Italic.ttf"
    assert variant.cjk_weight_name == "Regular"
    assert variant.css_weight == 400
    assert variant.is_italic is True


@pytest.mark.parametrize(
    ("suffix", "legacy_family", "legacy_subfamily", "typographic_subfamily", "is_bold"),
    [
        ("Regular", "Jetendard", "Regular", "Regular", False),
        ("Italic", "Jetendard", "Italic", "Italic", False),
        ("Bold", "Jetendard", "Bold", "Bold", True),
        ("BoldItalic", "Jetendard", "Bold Italic", "Bold Italic", True),
        ("Thin", "Jetendard Thin", "Regular", "Thin", False),
        ("LightItalic", "Jetendard Light", "Italic", "Light Italic", False),
        ("ExtraBold", "Jetendard ExtraBold", "Regular", "ExtraBold", False),
        ("ExtraBoldItalic", "Jetendard ExtraBold", "Italic", "ExtraBold Italic", False),
    ],
)
def test_variants_use_ribbi_legacy_naming(
    suffix: str,
    legacy_family: str,
    legacy_subfamily: str,
    typographic_subfamily: str,
    is_bold: bool,
) -> None:
    (variant,) = get_variants_by_names([suffix])

    assert variant.legacy_family_name("Jetendard") == legacy_family
    assert variant.subfamily_name == legacy_subfamily
    assert variant.typographic_subfamily_name == typographic_subfamily
    assert variant.is_bold is is_bold


def test_legacy_families_hold_at_most_four_ribbi_faces() -> None:
    families: dict[str, list[str]] = {}
    for variant in DEFAULT_VARIANTS:
        families.setdefault(variant.legacy_family_name("Jetendard"), []).append(
            variant.subfamily_name
        )

    assert len(families) == 7
    assert sorted(families["Jetendard"]) == ["Bold", "Bold Italic", "Italic", "Regular"]
    for name, subfamilies in families.items():
        if name != "Jetendard":
            assert sorted(subfamilies) == ["Italic", "Regular"]


def test_get_variants_by_names_rejects_unknown_variant() -> None:
    with pytest.raises(ValueError, match="Unsupported variant"):
        get_variants_by_names(["Regular", "BookItalic"])


def test_is_cjk_supported_ranges() -> None:
    assert is_cjk(0xAC00) is True
    assert is_cjk(0xD7A3) is True
    assert is_cjk(0x1100) is True
    assert is_cjk(0x3131) is True
    assert is_cjk(0xA960) is True
    assert is_cjk(0xD7FF) is True
    assert is_cjk(0x4E00) is True
    assert is_cjk(0x3001) is True
    assert is_cjk(0xFF01) is True
    assert is_cjk(ord("A")) is False


def test_collect_cjk_codepoints_adds_required_jamo() -> None:
    codepoints = collect_cjk_codepoints({0xAC00: "uniAC00", ord("A"): "A"})
    assert 0xAC00 in codepoints
    assert 0x1100 in codepoints
    assert 0x1161 in codepoints
    assert 0x11A8 in codepoints
    assert ord("A") not in codepoints


def test_derive_latin_advance_from_monospaced_sample() -> None:
    font = make_width_font({char: 600 for char in " A0Hinmw"})
    assert derive_latin_advance(font) == 600


def test_derive_latin_advance_rejects_non_monospaced_sample() -> None:
    font = make_width_font({char: 600 for char in " A0Hinmw"})
    font["hmtx"].metrics["m"] = (700, 0)
    with pytest.raises(ValueError, match="not monospaced"):
        derive_latin_advance(font)


def test_calculate_korean_target_width() -> None:
    assert calculate_korean_target_width(600) == 1200


def test_calculate_korean_target_width_rejects_invalid_advance() -> None:
    with pytest.raises(ValueError, match="positive"):
        calculate_korean_target_width(0)


def test_fitted_transform_centers_uncapped_glyph() -> None:
    fitted = calculate_fitted_transform(
        (100, -100, 900, 700),
        target_width=1200,
        requested_scale=1.0,
        safe_ymin=-300,
        safe_ymax=900,
        side_bearing_guard=20,
    )

    assert fitted.capped is False
    assert fitted.transformed_bounds == pytest.approx((200, -100, 1000, 700))
    assert fitted.left_side_bearing == 200


def test_fitted_transform_caps_unsafe_scale() -> None:
    fitted = calculate_fitted_transform(
        (0, -100, 1000, 800),
        target_width=1200,
        requested_scale=1.3,
        safe_ymin=-300,
        safe_ymax=900,
        side_bearing_guard=20,
    )

    assert fitted.capped is True
    assert fitted.scale == pytest.approx(1.125)
    assert fitted.transformed_bounds is not None
    assert fitted.transformed_bounds[0] >= 20
    assert fitted.transformed_bounds[2] <= 1180
    assert fitted.transformed_bounds[3] <= 900


def test_update_font_names_sets_required_records() -> None:
    font = make_name_font()
    update_font_names(font, "Jetendard", "Regular")

    name_table = font["name"]
    assert name_table.getName(1, 3, 1, 0x409).toUnicode() == "Jetendard"
    assert name_table.getName(2, 3, 1, 0x409).toUnicode() == "Regular"
    assert name_table.getName(4, 3, 1, 0x409).toUnicode() == "Jetendard Regular"
    assert name_table.getName(6, 3, 1, 0x409).toUnicode() == "Jetendard-Regular"
    assert name_table.getName(16, 3, 1, 0x409).toUnicode() == "Jetendard"
    assert name_table.getName(17, 3, 1, 0x409).toUnicode() == "Regular"


def test_update_font_names_supports_italic_postscript_names() -> None:
    font = make_name_font()
    update_font_names(font, "Jetendard", "Bold Italic")

    name_table = font["name"]
    assert name_table.getName(2, 3, 1, 0x409).toUnicode() == "Bold Italic"
    assert name_table.getName(4, 3, 1, 0x409).toUnicode() == "Jetendard Bold Italic"
    assert name_table.getName(6, 3, 1, 0x409).toUnicode() == "Jetendard-BoldItalic"
    assert name_table.getName(17, 3, 1, 0x409).toUnicode() == "Bold Italic"


def test_update_font_names_splits_legacy_and_typographic_families() -> None:
    font = make_name_font()
    update_font_names(
        font,
        "Jetendard",
        "Italic",
        typographic_subfamily_name="Light Italic",
        legacy_family_name="Jetendard Light",
    )

    name_table = font["name"]
    assert name_table.getName(1, 3, 1, 0x409).toUnicode() == "Jetendard Light"
    assert name_table.getName(2, 3, 1, 0x409).toUnicode() == "Italic"
    assert name_table.getName(4, 3, 1, 0x409).toUnicode() == "Jetendard Light Italic"
    assert name_table.getName(6, 3, 1, 0x409).toUnicode() == "Jetendard-LightItalic"
    assert name_table.getName(16, 3, 1, 0x409).toUnicode() == "Jetendard"
    assert name_table.getName(17, 3, 1, 0x409).toUnicode() == "Light Italic"
    assert name_table.getName(1, 1, 0, 0).toUnicode() == "Jetendard Light"


def test_font_revision_from_version() -> None:
    assert font_revision_from_version("0.1.1") == pytest.approx(0.011)
    assert font_revision_from_version("0.2.0") == pytest.approx(0.020)
    assert font_revision_from_version("1.0.0") == pytest.approx(1.0)
    assert font_revision_from_version("0.1.1") > font_revision_from_version("0.1.0")


@pytest.mark.parametrize("version", ["0.1", "0.1.10", "0.100.0", "0.1.1rc1"])
def test_font_revision_from_version_rejects_unencodable_versions(version: str) -> None:
    with pytest.raises(ValueError):
        font_revision_from_version(version)


def test_set_font_version_updates_revision_and_version_string() -> None:
    font = make_name_font()
    set_font_version(font, "0.1.1")

    assert font["head"].fontRevision == pytest.approx(0.011, abs=1e-4)
    version_string = font["name"].getName(5, 3, 1, 0x409).toUnicode()
    assert version_string == "Version 0.011; Jetendard 0.1.1"


def test_update_style_metadata_does_not_mark_extrabold_as_bold() -> None:
    font = make_style_font()
    font["head"].macStyle = 1
    font["OS/2"].fsSelection |= 1 << 5
    update_style_metadata(font, is_italic=False, css_weight=800)

    assert not font["head"].macStyle & (1 << 0)
    assert not font["OS/2"].fsSelection & (1 << 5)
    assert not font["OS/2"].fsSelection & (1 << 6)
    assert font["OS/2"].usWeightClass == 800


def test_update_style_metadata_sets_italic_and_bold_bits() -> None:
    font = make_style_font()
    update_style_metadata(font, is_italic=True, css_weight=700)

    assert font["head"].macStyle & (1 << 0)
    assert font["head"].macStyle & (1 << 1)
    assert font["OS/2"].fsSelection & (1 << 0)
    assert font["OS/2"].fsSelection & (1 << 5)
    assert not font["OS/2"].fsSelection & (1 << 6)
    assert font["OS/2"].usWeightClass == 700


def test_update_style_metadata_sets_regular_upright_bits() -> None:
    font = make_style_font()
    update_style_metadata(font, is_italic=False, css_weight=400, is_regular=True)

    assert not font["head"].macStyle & (1 << 0)
    assert not font["head"].macStyle & (1 << 1)
    assert not font["OS/2"].fsSelection & (1 << 0)
    assert not font["OS/2"].fsSelection & (1 << 5)
    assert font["OS/2"].fsSelection & (1 << 6)
    assert font["OS/2"].usWeightClass == 400


def test_enforce_monospace_flags() -> None:
    font = TTFont()
    post = newTable("post")
    post.isFixedPitch = 0
    font["post"] = post
    os2 = newTable("OS/2")
    os2.panose = DummyPanose()
    font["OS/2"] = os2

    enforce_monospace_flags(font)

    assert font["post"].isFixedPitch == 1
    assert font["OS/2"].panose.bProportion == 9


def test_integration_merge_skips_without_upstream_fonts(tmp_path: Path) -> None:
    latin_path = Path("upstream/jetbrainsmono/JetBrainsMonoNerdFontMono-Regular.ttf")
    cjk_path = Path("upstream/pretendard/Pretendard-Regular.ttf")
    if not latin_path.exists() or not cjk_path.exists():
        pytest.skip("upstream fonts have not been downloaded")

    output_path = tmp_path / "Jetendard-Regular.ttf"
    stats = merge_fonts(
        latin_path=latin_path,
        cjk_path=cjk_path,
        output_path=output_path,
        family_name="Jetendard",
        subfamily_name="Regular",
    )

    font = TTFont(str(output_path))
    cmap = font.getBestCmap()
    features = [record.FeatureTag for record in font["GSUB"].table.FeatureList.FeatureRecord]
    assert stats.copied_count > 10_000
    assert font["hmtx"].metrics[cmap[ord("가")]][0] == font["hmtx"].metrics[cmap[ord("A")]][0] * 2
    assert font["name"].getName(1, 3, 1, 0x409).toUnicode() == "Jetendard"
    assert font["post"].isFixedPitch == 1
    assert "calt" in features
    assert "ccmp" in features
    font.close()


def test_integration_merge_italic_metadata_skips_without_upstream_fonts(tmp_path: Path) -> None:
    variant = make_font_variant("Regular", "italic")
    latin_path = Path("upstream/jetbrainsmono") / variant.latin_filename
    cjk_path = Path("upstream/pretendard/Pretendard-Regular.ttf")
    if not latin_path.exists() or not cjk_path.exists():
        pytest.skip("upstream italic fonts have not been downloaded")

    output_path = tmp_path / "Jetendard-Italic.ttf"
    stats = merge_fonts(
        latin_path=latin_path,
        cjk_path=cjk_path,
        output_path=output_path,
        family_name="Jetendard",
        subfamily_name=variant.subfamily_name,
        typographic_subfamily_name=variant.typographic_subfamily_name,
        is_italic=variant.is_italic,
        css_weight=variant.css_weight,
    )

    font = TTFont(str(output_path))
    cmap = font.getBestCmap()
    features = [record.FeatureTag for record in font["GSUB"].table.FeatureList.FeatureRecord]
    assert stats.copied_count > 10_000
    assert font["hmtx"].metrics[cmap[ord("가")]][0] == font["hmtx"].metrics[cmap[ord("A")]][0] * 2
    assert font["name"].getName(2, 3, 1, 0x409).toUnicode() == "Italic"
    assert font["name"].getName(6, 3, 1, 0x409).toUnicode() == "Jetendard-Italic"
    assert font["head"].macStyle & (1 << 1)
    assert font["OS/2"].fsSelection & (1 << 0)
    assert "calt" in features
    assert "ccmp" in features
    font.close()


def test_integration_merge_light_uses_own_legacy_family(tmp_path: Path) -> None:
    variant = make_font_variant("Light", "normal")
    latin_path = Path("upstream/jetbrainsmono") / variant.latin_filename
    cjk_path = Path("upstream/pretendard/Pretendard-Light.ttf")
    if not latin_path.exists() or not cjk_path.exists():
        pytest.skip("upstream Light fonts have not been downloaded")

    output_path = tmp_path / "Jetendard-Light.ttf"
    merge_fonts(
        latin_path=latin_path,
        cjk_path=cjk_path,
        output_path=output_path,
        family_name="Jetendard",
        subfamily_name=variant.subfamily_name,
        typographic_subfamily_name=variant.typographic_subfamily_name,
        legacy_family_name=variant.legacy_family_name("Jetendard"),
        is_italic=variant.is_italic,
        is_bold=variant.is_bold,
        css_weight=variant.css_weight,
        font_version="0.1.1",
    )

    font = TTFont(str(output_path))
    name_table = font["name"]
    assert name_table.getDebugName(1) == "Jetendard Light"
    assert name_table.getDebugName(2) == "Regular"
    assert name_table.getDebugName(4) == "Jetendard Light"
    assert name_table.getDebugName(16) == "Jetendard"
    assert name_table.getDebugName(17) == "Light"
    assert font["OS/2"].usWeightClass == 300
    assert not font["OS/2"].fsSelection & ((1 << 0) | (1 << 5) | (1 << 6))
    assert font["head"].fontRevision == pytest.approx(0.011, abs=1e-4)
    font.close()


def test_full_matrix_integration_when_enabled(tmp_path: Path) -> None:
    if os.environ.get("JETENDARD_RUN_FULL_INTEGRATION") != "1":
        pytest.skip("set JETENDARD_RUN_FULL_INTEGRATION=1 to build the full variant matrix")

    missing_sources: list[Path] = []
    for variant in DEFAULT_VARIANTS:
        latin_path = Path("upstream/jetbrainsmono") / variant.latin_filename
        cjk_path = Path("upstream/pretendard") / f"Pretendard-{variant.cjk_weight_name}.ttf"
        if not latin_path.exists():
            missing_sources.append(latin_path)
        if not cjk_path.exists():
            missing_sources.append(cjk_path)
    if missing_sources:
        preview = ", ".join(str(path) for path in missing_sources[:4])
        pytest.skip(f"upstream fonts missing: {preview}")

    for variant in DEFAULT_VARIANTS:
        latin_path = Path("upstream/jetbrainsmono") / variant.latin_filename
        cjk_path = Path("upstream/pretendard") / f"Pretendard-{variant.cjk_weight_name}.ttf"
        output_path = tmp_path / f"Jetendard-{variant.output_suffix}.ttf"
        merge_fonts(
            latin_path=latin_path,
            cjk_path=cjk_path,
            output_path=output_path,
            family_name="Jetendard",
            subfamily_name=variant.subfamily_name,
            typographic_subfamily_name=variant.typographic_subfamily_name,
            legacy_family_name=variant.legacy_family_name("Jetendard"),
            is_italic=variant.is_italic,
            is_bold=variant.is_bold,
            css_weight=variant.css_weight,
            font_version="0.1.1",
        )

        font = TTFont(str(output_path))
        name_table = font["name"]
        assert name_table.getDebugName(1) == variant.legacy_family_name("Jetendard")
        assert name_table.getDebugName(2) == variant.subfamily_name
        assert name_table.getDebugName(16) == "Jetendard"
        assert name_table.getDebugName(17) == variant.typographic_subfamily_name
        assert bool(font["OS/2"].fsSelection & (1 << 5)) is variant.is_bold
        cmap = font.getBestCmap()
        features = [record.FeatureTag for record in font["GSUB"].table.FeatureList.FeatureRecord]
        assert font["hmtx"].metrics[cmap[ord("가")]][0] == (
            font["hmtx"].metrics[cmap[ord("A")]][0] * 2
        )
        assert bool(font["head"].macStyle & (1 << 1)) is variant.is_italic
        assert bool(font["OS/2"].fsSelection & (1 << 0)) is variant.is_italic
        assert cmap[0xE0B0]
        assert "ccmp" in features
        font.close()
