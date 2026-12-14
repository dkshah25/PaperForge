# Per-type checklists (load the section(s) that match the figure)

Contents: 1 Flowcharts/pipelines · 2 Neural-net/architecture diagrams · 3 Line/scatter plots · 4 Bar/box/violin · 5 Heatmaps/confusion matrices · 6 Microscopy/photos/medical · 7 Maps/geospatial · 8 Graphs/networks · 9 Tables rendered as images · 10 Equations & math in figures · 11 Multi-panel figures · 12 Poster/slide-reuse · 13 Common "tells" of a rushed figure

## 1. Flowcharts / pipelines
- Start and end nodes explicit. Every decision diamond has ≥2 labelled exits (Yes/No or condition).
- No node with in-degree 0 or out-degree 0 unless it is start/end/input/output.
- Count arrows vs. nodes: a connected pipeline of N nodes needs ≥N−1 edges. Missing edge = defect.
- Loops: loop condition labelled; no accidental infinite loop.
- Edge crossings minimised; crossing edges visually distinguished.
- Parallel branches visibly rejoin (merge node) or end separately.
- Terminology identical to Methods section; step numbers match text.

## 2. Neural-network / system architecture
- Tensor dimensions on every edge or layer (B×C×H×W), consistent with text and equations.
- Residual/skip connections drawn from the right source to the right sum point; "⊕" vs "⊗" vs concat distinguished and defined.
- Same block drawn identically each time; repeated blocks marked "×N" with N stated.
- Frozen vs trainable parts distinguished (and legend given).
- Training-time vs inference-time paths distinguished. Loss terms located where they attach.
- Inputs and outputs labelled with data type and shape. Dataflow direction unambiguous.
- Layer counts, hidden sizes, heads in diagram equal those in the hyper-parameter table.
- Don't use ImageNet-style clip-art without attribution.

## 3. Line / scatter plots
- Lines vs markers: markers if few points, lines if dense; interpolation not implying data that wasn't measured.
- Every series has a distinct colour AND a distinct line style/marker; direct labelling preferred over legend lookups with >5 entries.
- Legend order matches visual order at the right edge.
- Shaded band meaning stated (CI/SD/SEM). Seeds/replicates count stated.
- Overplotting: alpha, subsampling, 2D density. Outliers not silently clipped by axis limits (state if clipped).
- Log scale: tick labels at decades; minor ticks sensible; no zero on log axis.
- Time axes: units, origin, date format. Regression lines: equation/R²/CI stated if shown.
- Reference lines (y=x, chance, SOTA) present and labelled.
- Check x-label/y-label not swapped; check units (ms vs s, %, fraction vs percent).

## 4. Bar / box / violin plots
- Bar charts start at zero (unless justified & flagged). No 3D. No dual axes.
- Error bars defined; individual points overlaid for n < ~20.
- Box plots: whisker definition (1.5 IQR?) and n stated; violins: bandwidth/ truncation stated.
- Category order meaningful (sorted or logical), long labels rotated ≤45° or horizontal bars used.
- Stacked bars: only when parts-to-whole matter; segment order consistent; legend order matches stacking.
- Significance brackets don't overlap each other or data; stars defined.
- Percentages sum to 100 where they should.

## 5. Heatmaps / confusion matrices / attention maps
- Colourbar with units and limits; sequential vs diverging matches data semantics; symmetric limits for diverging.
- Cell annotations legible against every cell colour (white on dark, black on light — check both extremes!).
- Axis labels name the quantity (True vs Predicted — which is rows?); class ordering stated; normalisation stated (row/col/all).
- Square cells unless aspect has meaning; no interpolation blur unless intentional (set `interpolation='nearest'`).
- Attention/saliency overlays: base image visible; opacity noted; same scale across compared samples.
- Dendrograms/ordering: method named.

## 6. Microscopy / photos / medical / satellite
- Scale bar (with units) in every image or stated in caption; bar not clipped; contrast against background.
- Magnification/ pixel size / modality / stain / channel colours stated; channel colours CVD-safe (magenta/green rather than red/green).
- Insets: boxed region on parent image matches inset content; scale of inset stated.
- Uniform processing across compared images (same brightness/contrast); any non-linear adjustment disclosed.
- No cloned/duplicated regions, no abrupt background discontinuities (splice lines), no reused panels between figures with different labels — flag neutrally, request originals.
- Radiology/orientation markers (L/R) correct; patient identifiers/ DICOM overlays / EXIF / faces removed (privacy).
- Arrowheads/asterisks that mark features: visible on both light and dark regions, not covering the feature.
- Satellite/maps: north arrow, scale, projection, date/sensor, legend, attribution.

## 7. Maps / geospatial
- Projection stated if area/distance matter; scale bar + north arrow; legend classes with units and breaks method.
- Choropleth: normalised (per capita) vs raw counts; colour scheme sequential; small regions visible (insets).
- Place-name labels do not collide; labels on water not hidden by land fill.
- Data/boundary sources cited; disputed borders handled per venue policy.

## 8. Graphs / networks
- Node labels readable or intentionally omitted with a stated reason; no hairball without layout justification.
- Edge direction arrows, weights encoded and in legend; node size/colour mapping in legend.
- Layout algorithm and random seed noted if layout matters; clusters labelled.
- Degree distributions on log–log with fit method, range, and goodness-of-fit.

## 9. Tables rendered as images
- Prefer real text tables. If image: ≥ 7 pt, selectable text, aligned decimals, units in header, best result marked and explained, no vertical-rule clutter, no screenshot of Excel (gridlines, tab names, cell selection, red squiggles).
- Numbers match prose. Significant digits consistent.

## 10. Equations / math inside figures
- Symbols identical to manuscript (italic variables, upright operators, bold vectors/matrices consistently).
- Subscripts/superscripts ≥ 5 pt at final size; no overlap with neighbouring terms.
- Minus signs are real minus (−), not hyphen; multiplication × or · consistent.

## 11. Multi-panel figures
- Labels (a), (b)… same font/size/weight/position; not overlapping data; referenced in caption AND text.
- Panels share axes/legends where claimed; duplicated legends removed; units not repeated needlessly but never missing.
- Equal baseline alignment of panel frames; consistent line widths and font sizes across panels (a common failure: panels made in different tools).
- Colours reused with the same meaning across panels.
- Panel ordering follows the narrative.

## 12. Slide/poster reuse
- Slide screenshots, dark backgrounds, animations remnants, 16:9 aspect crammed into a column, text < 7 pt after scaling — all defects in a paper.

## 13. Tells of a rushed figure (grep for these visually)
- Default matplotlib blue/orange palette and boxed legend; default Excel gradient/shadow; "Series1"/"Column B" labels; "Figure 1" or title duplicating the caption inside the image; untouched variable names like `acc_val_mean`, `lr_1e-4_run3`; snake_case or code identifiers in labels; inconsistent decimals (0.9 vs 0.912); `nan`/`inf`/`#DIV/0!` anywhere; axes labelled "x"/"y"; missing units; clipped tick labels at the edge ("0.0" half cut); legend covering the best curve; mixed fonts (Arial in diagram, Times in paper); stray gridlines; empty panel; mis-sized fonts after resizing the whole figure; blurry logo; PowerPoint selection handles or red wavy spellcheck underlines baked in.
