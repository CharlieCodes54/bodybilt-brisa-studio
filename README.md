# BodyBilt × ErgoGenesis — Brisa Color Studio

Interactive product exploration demo showcasing a complete **BodyBilt / ErgoGenesis ergonomic office** upholstered across all **54 official Ultrafabrics Brisa Original (Grade 4)** finishes.

**Live demo:** https://charliecodes54.github.io/bodybilt-brisa-studio/

## What's Included
- **Before / After Workstation Slider** comparing a standard office setup against a pixel-aligned ErgoGenesis workstation:
  - BodyBilt Executive Chair (all 54 Brisa finishes)
  - [Series 2 Height-Adjustable Desk](https://bodybilt.com/product/series-2-height-adjustable-desk/)
  - [Multi-Flex Monitor Mount](https://bodybilt.com/product/multi-flex-mount/)
  - [Elevator Under-Desk CPU Holder](https://bodybilt.com/product/elevator-cpu-holder/)
- **All 54 Finishes Catalog** with family filters (`Hazey` categorized under *Cool Grays / Charcoal / Black*), search, `In-Room / Studio Chair / Swatch` switcher, shortlist export, and swatch-inset lightbox.
- **Interactive v2 Color Tournament** with fair bye rotation, Solo Check gate, Kill Both cuts, Undo, optional True Runner-Up playoff, and a shareable build summary export for a BodyBilt specialist. Results are stored locally in the visitor's browser (`localStorage`).

## Repo Structure
- `index.html` — Zero-dependency single-page app matching `bodybilt.com`'s palette (`#17192a`, `#449db8`, `#7cde57`, `#f5f4f4`, `#ffffff`) and typography (`Poppins` + `Rubik`).
- `assets/` — Optimized WebP images (`before-office.webp`, 54 `room/`, 54 `chair/`, 54 `swatch/`).
- `scripts/generate_scene_anchors.py` — Generates the `4:3` ErgoGenesis anchor room and pixel-aligned `before_standard_office.png`.
- `scripts/generate_studio_library.py` — Anchor-locked 54-finish batch generator with automated background-lock and color/luminance QA.
- `scripts/build_site.py` — Encodes optimized WebP assets, computes swatch hex values, and embeds the 54-finish manifest into `index.html`.
- `source-refs/`, `raw-outputs/`, `logs/` — Gitignored local working artifacts.

## Note
Independent concept prototype built for visual exploration. Digital monitor colors vary; always confirm final upholstery selections with physical Ultrafabrics Brisa swatch samples from a BodyBilt specialist.
