# md2pdf — Reference

Convert any markdown file to a professionally styled PDF. Typora clean-light theme, Segoe UI font, zero pip dependencies.

## Features

- **Typora clean-light theme** — accent blue H2, teal H3, warm dark body text
- **Segoe UI** font (falls back to DejaVu Sans on Linux without Windows fonts)
- **11 CSS px** body text (8.25pt) — matches Typora's rendering
- **Tables**: full grid borders, header shading, alternating row stripes
- **Inline formatting**: bold, italic, strikethrough, inline code with background
- **Code blocks** with syntax highlighting (via pygments if available)
- **Headings** H1-H6 with colored hierarchy and underlines for H1/H2
- **Lists** with bullet/numbered markers and nesting
- **Blockquotes** with accent left bar
- **Horizontal rules**, **page numbers**, **automatic page breaks** with margin clipping
- **TrueType font embedding with glyph subsetting** — ~75% smaller PDFs, no visual change
- **Em-dash and smart punctuation** support (WinAnsi mapping)
- **A4 paper** with balanced margins

## Customization

The `Theme` dataclass in `md2pdf.py` controls all styling:

| Setting | Default | Notes |
|---------|---------|-------|
| Page size | A4 (595 x 842pt) | Change `page_width`/`page_height` for Letter |
| Body font | 8.25pt | Typora 11 CSS px = 8.25 PDF pt |
| Top margin | 113pt (~40mm) | |
| Bottom margin | 42pt (~15mm) | |
| Side margins | 42pt (~15mm) | |
| H2 color | `#5e9ed6` | Accent blue |
| H3 color | `#26a69a` | Accent teal |
| Text color | `#2c3e50` | Warm dark |
| Stripe bg | `#f5f5f5` | Alternating table rows |

## Requirements

- Python 3.8+ (stdlib only, no pip)
- Pygments optional (code highlighting)
- Fonts: Segoe UI (`/mnt/c/Windows/Fonts/` on WSL) or DejaVu Sans fallback

## Install on New Machine

```bash
bash install-skills.sh
```
