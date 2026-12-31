# Harpoon brand assets

[Open the visual guide](guide.html) · [Full-page preview](guide-preview.png) · [Flat banner](social/banner-blood-flat.png) · [Crimson banner](social/banner-crimson.png) · [Color values](palette.json)

Use **harpoon** in lowercase for the wordmark and every logo lockup, including the app sidebar. Write **Harpoon** in prose, headings, titles, documentation and accessible labels.

The visual guide embeds the artwork and all six app fonts. Open it directly in a browser, even offline. Keep the extracted folder together so the guide's asset links work.

## Typography and color

- The wordmark uses Space Grotesk Bold with individually adjusted letter spacing. Use the supplied outlines to keep that spacing intact across renderers. No font installation is required.
- Use Space Grotesk Regular, Medium, SemiBold and Bold for interface copy and headings. Use JetBrains Mono Regular and SemiBold for commands, identifiers and tabular values. See the [Space Grotesk license](licenses/SpaceGrotesk-OFL.txt) and [JetBrains Mono license](licenses/JetBrainsMono-OFL.txt).

## App themes

The sidebar uses a 22 px mark, an 8 px gap and lowercase Space Grotesk Bold at 15.5 px. The wordmark takes the theme’s text color. The mark runs from tip to tail with stops at 0%, 48% and 100%.

| Role | Obsidian Dark | Bone Light |
| --- | --- | --- |
| Canvas | `#0B0A0B` | `#F6F5F2` |
| Sidebar | `#0F0D0E` | `#EFEDE8` |
| Surface | `#151314` | `#FFFFFF` |
| Border | `#221E20` | `#E2E0DB` |
| Text | `#EDE4D2` | `#211E20` |
| Secondary | `#C6BAA8` | `#484649` |
| Muted | `#988E84` | `#6B6968` |
| Crimson | `#5C0816` | `#5C0816` |
| Sidebar mark | [Bone](marks/sidebar-bone.svg) | [Deep Garnet](marks/sidebar-garnet.svg) |
| Gradient | `#EDE4D2` → `#E2D4BC` → `#D0C0A4` | `#5C0816` → `#4B0611` → `#220308` |

The `themes.obsidian` and `themes.bone` entries in [palette.json](palette.json) follow the app’s workbench theme. Use `sidebarMark` for the gradient and `text` for the lettering. The app tile has its own radial background under `iconBackground`.

## Banners

Both 2400 × 960 banners use the same centered Bone (`#EDE4D2`) mark and wordmark. The lettering is outlined and the artwork spans 26.5% of the canvas width.

| Treatment | Background | Artwork |
| --- | --- | --- |
| Blood Red | Solid `#42050F` across the canvas | [SVG](social/banner-blood-flat.svg) · [PNG](social/banner-blood-flat.png) |
| Crimson | Deep Garnet vignette shared with the Open Graph card | [SVG](social/banner-crimson.svg) · [PNG](social/banner-crimson.png) |

Use `flatBackground` for the solid field and `background` for the radial gradient. The radial stops are `#4B0611`, `#3A040E`, `#220308` and `#100205`.

## Choose an asset

| Use | File |
| --- | --- |
| App icon or launcher | [Scalable master](harpoon.svg) or [PNG master](harpoon.png) |
| Linux and WSLg | [512 px PNG](desktop/png/harpoon-512.png) and the smaller sizes in `desktop/png` |
| macOS app bundle | [Harpoon.icns](desktop/Harpoon.icns) with transparent padding for the Dock |
| Windows | [harpoon.ico](desktop/harpoon.ico) with ten sizes from 16 to 256 px |
| Toolbar or tray | [Bone](marks/mark-bone.svg), [Deep Garnet](marks/mark-garnet.svg), [white](marks/mark-white.svg), [black](marks/mark-black.svg) or [inline SVG with currentColor](marks/mark-current.svg) |
| Header and README | [On dark](logos/horizontal-on-dark.svg) or [on light](logos/horizontal-on-light.svg) |
| Horizontal logo without a tile | [On dark](logos/bare-horizontal-on-dark.svg), [on light](logos/bare-horizontal-on-light.svg) or [on crimson](logos/bare-horizontal-on-crimson.svg) |
| Compact or centered placement | [Stacked on dark](logos/stacked-on-dark.svg) or [stacked on light](logos/stacked-on-light.svg) |
| Single-color logo | [On dark](logos/mono-on-dark.svg) or [on light](logos/mono-on-light.svg) |
| Name alone | [On dark](logos/wordmark-on-dark.svg) or [on light](logos/wordmark-on-light.svg) |
| Browser tab | [SVG](web/favicon.svg) and [ICO fallback](web/favicon.ico) |
| Home screen | [Apple touch icon](web/apple-touch-icon.png), [192 px](web/icon-192.png), [512 px](web/icon-512.png) and [maskable 512 px](web/maskable-512.png) |
| Profile image | [Square avatar](social/avatar.png) with room for circular crops |
| Repository and link cards | [GitHub 1280 × 640](social/github.png) and [Open Graph 1200 × 630](social/open-graph.png) |

## Placement

- The suffix describes the surface behind the logo. Each SVG in `logos/` has a transparent PNG companion at twice its dimensions.
- Use the icon by itself when space is tight. Leave at least a quarter of the icon or bare mark width as clear space on all sides. Keep the built-in spacing for launchers and browser tabs.
- Preserve the upward angle, single barb, parallel shaft and original proportions. The master includes the corners, rim and shadow. Use the full-bleed mobile or avatar files for a host that adds its own crop.
- For a native single-color glyph, the solid mark uses a 108 × 108 viewBox. The sidebar marks and app icon use 128 × 128. Use the full icon artwork when drawing the tile.

## File integrity

After extracting the archive, run `sha256sum -c SHA256SUMS` on Linux or `shasum -a 256 -c SHA256SUMS` on macOS from this directory.

