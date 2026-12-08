# Changelog

All notable changes to Jetendard are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.1] - 2026-12-08

### Fixed

- Thin rendering on Windows in applications that resolve a GDI font through
  DirectWrite, such as KiTTY's default Direct2D renderer
  ([#2](https://github.com/kuskhan/jetendard/issues/2)). All 16 faces previously
  shared the legacy family name (`name` ID 1) `Jetendard`, so DirectWrite could
  select a lighter face than GDI for `Jetendard` at weight 400.
- ExtraBold faces no longer set the BOLD style bits (`OS/2.fsSelection` bit 5
  and `head.macStyle` bit 0). Only the Bold weight is marked as bold.

### Changed

- Font naming now follows the OpenType RIBBI model:
  - `Jetendard` contains only Regular, Italic, Bold and Bold Italic.
  - Every other weight has its own legacy family (`Jetendard Thin`,
    `Jetendard ExtraLight`, `Jetendard Light`, `Jetendard Medium`,
    `Jetendard SemiBold` and `Jetendard ExtraBold`), with a `Regular` or
    `Italic` subfamily.
  - Every face keeps the typographic family `Jetendard` (name IDs 16/17), so
    macOS, Windows Terminal, editors and browsers still show one 16-face family.
- Windows GDI applications (such as PuTTY and KiTTY) now list non-RIBBI weights
  as separate families. Users of those weights must reselect them after
  upgrading.
- Font files now carry the Jetendard release version in `head.fontRevision`
  and name ID 5 (`Version 0.011; Jetendard 0.1.1`) instead of the inherited
  JetBrainsMono version `2.304`.

### Added

- `--font-version` CLI option to set the version stamped into the fonts. It
  defaults to the installed package version.
- README section on font family names and the Windows upgrade steps.

### Upgrade notes

- On Windows, uninstall every existing Jetendard face before installing this
  release, so that cached font metadata is not reused.

## [0.1.0] - 2026-07-06

### Added

- Reproducible font builder that merges ligature-enabled JetBrainsMono Nerd Font
  Mono (Latin glyphs, ligatures and Nerd Font symbols) with Pretendard Korean and
  CJK glyphs, fitted to exactly two Latin monospace advances.
- Full 16-variant matrix: Thin to ExtraBold, upright and italic. Italic variants
  use upright Pretendard Korean/CJK glyphs.
- TTF, OTF-compatible and WOFF2 outputs, plus `jetendard.css` for web use.
- `jetendard` CLI with `--all`, `--variants`, `--weights`, `--styles` and
  `--korean-scale` options. The default Korean scale is `1.15`.
- Upstream download script for the pinned JetBrainsMono Nerd Font and
  Pretendard archives.
- README in English and Korean, with screenshots and visual check samples.

[Unreleased]: https://github.com/kuskhan/jetendard/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/kuskhan/jetendard/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/kuskhan/jetendard/releases/tag/v0.1.0
