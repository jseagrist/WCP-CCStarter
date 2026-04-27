#!/usr/bin/env python3
"""
md2pdf.py — Zero-dependency markdown to PDF converter.
Karpathy style: one file, stdlib only (+ pygments if available for code highlighting).

Renders GitHub-Flavored Markdown to a professionally styled PDF using a
hand-rolled PDF writer. No weasyprint, no reportlab, no puppeteer, no npm.

Usage:
    python3 md2pdf.py input.md [output.pdf]

Supports: headings, bold, italic, strikethrough, inline code, code blocks,
tables (GFM), bullet/numbered lists, nested lists, blockquotes, horizontal
rules, links, page numbers, and automatic page breaks.

Font: DejaVu Sans (ships with Ubuntu/WSL). 11pt body text.
"""

import struct, zlib, re, os, sys, io, hashlib
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path

# ── Optional: pygments for code highlighting ──────────────────────────────────

try:
    from pygments import highlight as pyg_highlight
    from pygments.lexers import get_lexer_by_name, TextLexer
    from pygments.token import Token
    HAS_PYGMENTS = True
except ImportError:
    HAS_PYGMENTS = False

# ══════════════════════════════════════════════════════════════════════════════
# PART 1: TTF FONT PARSER
# ══════════════════════════════════════════════════════════════════════════════

class TTFFont:
    """Minimal TrueType font parser — extracts metrics needed for PDF embedding."""

    def __init__(self, path):
        self.path = path
        with open(path, "rb") as f:
            self.data = f.read()
        self._tables = {}
        self._parse_offset_table()
        self._parse_head()
        self._parse_hhea()
        self._parse_maxp()
        self._parse_cmap()
        self._parse_hmtx()
        self._parse_os2()
        self._parse_name()
        self._parse_post()

    def _parse_offset_table(self):
        # TTF offset table: uint32 scaler, uint16 numTables, ...
        num_tables = struct.unpack_from(">H", self.data, 4)[0]
        for i in range(num_tables):
            off = 12 + i * 16
            tag = self.data[off:off+4].decode("ascii")
            checksum, offset, length = struct.unpack_from(">III", self.data, off + 4)
            self._tables[tag] = (offset, length)

    def _t(self, tag):
        off, length = self._tables[tag]
        return self.data[off:off+length]

    def _parse_head(self):
        d = self._t("head")
        self.units_per_em = struct.unpack_from(">H", d, 18)[0]
        self.x_min, self.y_min, self.x_max, self.y_max = struct.unpack_from(">hhhh", d, 36)
        self.index_to_loc_format = struct.unpack_from(">h", d, 50)[0]

    def _parse_hhea(self):
        d = self._t("hhea")
        self.ascent = struct.unpack_from(">h", d, 4)[0]
        self.descent = struct.unpack_from(">h", d, 6)[0]
        self.line_gap = struct.unpack_from(">h", d, 8)[0]
        self.num_h_metrics = struct.unpack_from(">H", d, 34)[0]

    def _parse_maxp(self):
        d = self._t("maxp")
        self.num_glyphs = struct.unpack_from(">H", d, 4)[0]

    def _parse_os2(self):
        d = self._t("OS/2")
        self.avg_char_width = struct.unpack_from(">h", d, 2)[0]
        self.weight_class = struct.unpack_from(">H", d, 4)[0]
        self.cap_height = 0
        if len(d) >= 90:
            self.cap_height = struct.unpack_from(">h", d, 88)[0]
        if self.cap_height == 0:
            self.cap_height = int(self.ascent * 0.7)
        # Typo metrics (preferred)
        self.typo_ascender = struct.unpack_from(">h", d, 68)[0]
        self.typo_descender = struct.unpack_from(">h", d, 70)[0]
        self.typo_line_gap = struct.unpack_from(">h", d, 72)[0]

    def _parse_name(self):
        d = self._t("name")
        count, string_offset = struct.unpack_from(">HH", d, 2)
        self.font_family = ""
        self.font_subfamily = ""
        self.ps_name = ""
        for i in range(count):
            off = 6 + i * 12
            pid, eid, lid, nid, length, soff = struct.unpack_from(">HHHHHH", d, off)
            raw = d[string_offset + soff:string_offset + soff + length]
            if pid == 3 and eid == 1:  # Windows Unicode BMP
                val = raw.decode("utf-16-be", errors="replace")
            elif pid == 1:  # Mac Roman
                val = raw.decode("latin-1", errors="replace")
            else:
                continue
            if nid == 1 and not self.font_family:
                self.font_family = val
            elif nid == 2 and not self.font_subfamily:
                self.font_subfamily = val
            elif nid == 6 and not self.ps_name:
                self.ps_name = val

    def _parse_post(self):
        d = self._t("post")
        self.italic_angle = struct.unpack_from(">i", d, 4)[0] / 65536.0
        self.is_fixed_pitch = struct.unpack_from(">I", d, 12)[0] != 0

    def _parse_cmap(self):
        d = self._t("cmap")
        num_subtables = struct.unpack_from(">H", d, 2)[0]
        # Prefer format 4 (BMP), platform 3 encoding 1
        best_offset = None
        for i in range(num_subtables):
            off = 4 + i * 8
            pid, eid, table_off = struct.unpack_from(">HHI", d, off)
            if pid == 3 and eid == 1:
                best_offset = table_off
                break
            if pid == 1 and eid == 0 and best_offset is None:
                best_offset = table_off

        self._cmap = {}
        if best_offset is None:
            return

        fmt = struct.unpack_from(">H", d, best_offset)[0]
        if fmt == 4:
            self._parse_cmap_format4(d, best_offset)
        elif fmt == 12:
            self._parse_cmap_format12(d, best_offset)

    def _parse_cmap_format4(self, d, off):
        seg_count = struct.unpack_from(">H", d, off + 6)[0] // 2
        base = off + 14
        end_codes = [struct.unpack_from(">H", d, base + 2 * i)[0] for i in range(seg_count)]
        base2 = base + seg_count * 2 + 2  # +2 for reservedPad
        start_codes = [struct.unpack_from(">H", d, base2 + 2 * i)[0] for i in range(seg_count)]
        base3 = base2 + seg_count * 2
        id_deltas = [struct.unpack_from(">h", d, base3 + 2 * i)[0] for i in range(seg_count)]
        base4 = base3 + seg_count * 2
        id_range_offsets_raw = [struct.unpack_from(">H", d, base4 + 2 * i)[0] for i in range(seg_count)]

        for seg in range(seg_count):
            start, end = start_codes[seg], end_codes[seg]
            delta = id_deltas[seg]
            roff = id_range_offsets_raw[seg]
            for code in range(start, end + 1):
                if roff == 0:
                    gid = (code + delta) & 0xFFFF
                else:
                    idx = roff // 2 + (code - start) + seg - seg_count
                    gid_off = base4 + 2 * idx
                    if gid_off + 2 <= len(d):
                        gid = struct.unpack_from(">H", d, gid_off)[0]
                        if gid != 0:
                            gid = (gid + delta) & 0xFFFF
                    else:
                        gid = 0
                if gid != 0:
                    self._cmap[code] = gid

    def _parse_cmap_format12(self, d, off):
        n_groups = struct.unpack_from(">I", d, off + 12)[0]
        for i in range(n_groups):
            goff = off + 16 + i * 12
            start_code, end_code, start_gid = struct.unpack_from(">III", d, goff)
            for code in range(start_code, end_code + 1):
                self._cmap[code] = start_gid + (code - start_code)

    def _parse_hmtx(self):
        d = self._t("hmtx")
        self._widths = []
        last_w = 0
        for i in range(self.num_h_metrics):
            w = struct.unpack_from(">H", d, i * 4)[0]
            self._widths.append(w)
            last_w = w
        # Remaining glyphs use the last advance width
        remaining = self.num_glyphs - self.num_h_metrics
        self._widths.extend([last_w] * remaining)

    def glyph_id(self, char_code):
        return self._cmap.get(char_code, 0)

    def char_width(self, char_code):
        gid = self.glyph_id(char_code)
        if gid < len(self._widths):
            return self._widths[gid]
        return self.avg_char_width

    def scale(self, font_size):
        """Returns scale factor to convert font units to PDF points."""
        return font_size / self.units_per_em


# ══════════════════════════════════════════════════════════════════════════════
# PART 1b: TTF SUBSETTER — strips unused glyph data from a TTF
# ══════════════════════════════════════════════════════════════════════════════

class TTFSubsetter:
    """Produce a subset TTF containing only glyph data for a given set of GIDs.

    Preserves GID numbering by leaving unused glyf entries zero-length in loca,
    so cmap/hmtx/hhea/maxp/post pass through unchanged — the PDF font dict
    (Encoding, Widths, FontDescriptor) stays valid without modification.
    Still captures ~95% of the size savings because glyf dominates font size.
    """

    def __init__(self, ttf: "TTFFont"):
        self.ttf = ttf
        self.data = ttf.data
        self.tables = ttf._tables

    def _t(self, tag: str) -> bytes:
        off, length = self.tables[tag]
        return self.data[off:off+length]

    def _loca_offsets(self) -> list:
        loca = self._t("loca")
        n = self.ttf.num_glyphs
        fmt = self.ttf.index_to_loc_format
        offsets = []
        if fmt == 0:
            for i in range(n + 1):
                offsets.append(struct.unpack_from(">H", loca, i * 2)[0] * 2)
        else:
            for i in range(n + 1):
                offsets.append(struct.unpack_from(">I", loca, i * 4)[0])
        return offsets

    def _closure_composites(self, gids: set) -> set:
        """Transitively add component GIDs referenced by composite glyphs."""
        glyf = self._t("glyf")
        offsets = self._loca_offsets()
        result = set(gids)
        stack = list(gids)
        n = self.ttf.num_glyphs
        while stack:
            gid = stack.pop()
            if gid >= n:
                continue
            start = offsets[gid]
            end = offsets[gid + 1]
            if end - start < 10:
                continue
            num_contours = struct.unpack_from(">h", glyf, start)[0]
            if num_contours >= 0:
                continue  # simple glyph
            p = start + 10  # skip numContours + bbox (int16 x 4)
            while p + 4 <= end:
                flags = struct.unpack_from(">H", glyf, p)[0]
                comp_gid = struct.unpack_from(">H", glyf, p + 2)[0]
                if comp_gid not in result:
                    result.add(comp_gid)
                    stack.append(comp_gid)
                p += 4
                p += 4 if (flags & 0x0001) else 2  # ARG_1_AND_2_ARE_WORDS
                if flags & 0x0008:       # WE_HAVE_A_SCALE
                    p += 2
                elif flags & 0x0040:     # WE_HAVE_AN_X_AND_Y_SCALE
                    p += 4
                elif flags & 0x0080:     # WE_HAVE_A_TWO_BY_TWO
                    p += 8
                if not (flags & 0x0020): # MORE_COMPONENTS
                    break
        return result

    def _build_glyf_loca(self, used_gids: set):
        glyf = self._t("glyf")
        offsets = self._loca_offsets()
        n = self.ttf.num_glyphs

        new_glyf = bytearray()
        new_offsets = [0] * (n + 1)

        for gid in range(n):
            new_offsets[gid] = len(new_glyf)
            if gid in used_gids:
                start = offsets[gid]
                end = offsets[gid + 1]
                if end > start:
                    new_glyf.extend(glyf[start:end])
                    # Align to 2 bytes so loca short format offsets (÷2) stay lossless
                    if len(new_glyf) % 2:
                        new_glyf.append(0)
        new_offsets[n] = len(new_glyf)

        max_off = max(new_offsets) if new_offsets else 0
        if max_off <= 0x1FFFE:
            loca_format = 0
            new_loca = bytearray(2 * (n + 1))
            for i, off in enumerate(new_offsets):
                struct.pack_into(">H", new_loca, i * 2, off // 2)
        else:
            loca_format = 1
            new_loca = bytearray(4 * (n + 1))
            for i, off in enumerate(new_offsets):
                struct.pack_into(">I", new_loca, i * 4, off)

        return bytes(new_glyf), bytes(new_loca), loca_format

    def subset(self, used_gids: set) -> bytes:
        used_gids = set(used_gids) | {0}          # always keep .notdef
        used_gids = self._closure_composites(used_gids)

        new_glyf, new_loca, loca_format = self._build_glyf_loca(used_gids)

        new_head = bytearray(self._t("head"))
        struct.pack_into(">I", new_head, 8, 0)           # checksumAdjustment placeholder
        struct.pack_into(">h", new_head, 50, loca_format)

        new_tables = {}
        for tag, (off, length) in self.tables.items():
            if tag == "DSIG":                             # signature invalidated by subsetting
                continue
            new_tables[tag] = self.data[off:off+length]
        new_tables["glyf"] = new_glyf
        new_tables["loca"] = new_loca
        new_tables["head"] = bytes(new_head)

        return self._serialize(new_tables)

    def _serialize(self, new_tables: dict) -> bytes:
        tags = sorted(new_tables.keys())
        n = len(tags)

        max_pow2 = 1
        while max_pow2 * 2 <= n:
            max_pow2 *= 2
        search_range = max_pow2 * 16
        entry_selector = max_pow2.bit_length() - 1
        range_shift = n * 16 - search_range

        out = bytearray()
        out.extend(struct.pack(">IHHHH", 0x00010000, n,
                               search_range, entry_selector, range_shift))

        dir_start = len(out)
        out.extend(b"\x00" * (16 * n))

        meta = {}
        for tag in tags:
            while len(out) % 4 != 0:
                out.append(0)
            offset = len(out)
            td = new_tables[tag]
            out.extend(td)
            length = len(td)
            padded = td + b"\x00" * ((-length) % 4)
            checksum = 0
            for i in range(0, len(padded), 4):
                checksum = (checksum + struct.unpack_from(">I", padded, i)[0]) & 0xFFFFFFFF
            meta[tag] = (checksum, offset, length)

        for i, tag in enumerate(tags):
            checksum, offset, length = meta[tag]
            tag_bytes = tag.encode("ascii").ljust(4, b" ")
            struct.pack_into(">4sIII", out, dir_start + i * 16,
                             tag_bytes, checksum, offset, length)

        # head.checksumAdjustment = 0xB1B0AFBA - sum of whole file as uint32
        padded_full = bytes(out) + b"\x00" * ((-len(out)) % 4)
        whole_sum = 0
        for i in range(0, len(padded_full), 4):
            whole_sum = (whole_sum + struct.unpack_from(">I", padded_full, i)[0]) & 0xFFFFFFFF
        checksum_adj = (0xB1B0AFBA - whole_sum) & 0xFFFFFFFF

        _, head_offset, _ = meta["head"]
        struct.pack_into(">I", out, head_offset + 8, checksum_adj)

        return bytes(out)


# ══════════════════════════════════════════════════════════════════════════════
# PART 2: PDF WRITER
# ══════════════════════════════════════════════════════════════════════════════

class PDFWriter:
    """Low-level PDF file writer with TrueType font embedding + subsetting."""

    # WinAnsiEncoding positions 0x80-0x9F that map to Unicode codepoints above U+00FF.
    # Needed to resolve content-stream bytes back to Unicode for GID tracking.
    WINANSI_TO_UNICODE = {
        0x80: 0x20AC, 0x82: 0x201A, 0x83: 0x0192, 0x84: 0x201E,
        0x85: 0x2026, 0x86: 0x2020, 0x87: 0x2021, 0x88: 0x02C6,
        0x89: 0x2030, 0x8A: 0x0160, 0x8B: 0x2039, 0x8C: 0x0152,
        0x8E: 0x017D, 0x91: 0x2018, 0x92: 0x2019, 0x93: 0x201C,
        0x94: 0x201D, 0x95: 0x2022, 0x96: 0x2013, 0x97: 0x2014,
        0x98: 0x02DC, 0x99: 0x2122, 0x9A: 0x0161, 0x9B: 0x203A,
        0x9C: 0x0153, 0x9E: 0x017E, 0x9F: 0x0178,
    }

    def __init__(self):
        self._objects = []  # list of bytes
        self._offsets = []
        self._pages = []
        self._fonts = {}   # tag -> (obj_num, TTFFont, size_factor)
        self._subset_info = {}  # tag -> [font_file_obj_num, ttf, used_gids_set]
        self._buf = io.BytesIO()

    @classmethod
    def _resolve_code(cls, code: int) -> int:
        """Map WinAnsi byte 0x80-0x9F to its true Unicode codepoint."""
        if 0x80 <= code <= 0x9F:
            return cls.WINANSI_TO_UNICODE.get(code, code)
        return code

    def _add_obj(self, content: bytes) -> int:
        """Add a PDF object, return its 1-based object number."""
        self._objects.append(content)
        return len(self._objects)

    def embed_font(self, tag: str, ttf: TTFFont) -> int:
        """Embed a TTF font and return the font object number.

        Writes a placeholder full-font stream; the actual bytes are replaced
        with a subset in _finalize_subsets() immediately before serialization.
        """
        # Placeholder font file stream — will be replaced by subset at write() time.
        font_file_content = (
            f"<< /Length {len(ttf.data)} /Length1 {len(ttf.data)} >>\n"
            f"stream\n"
        ).encode() + b"\x00" * len(ttf.data) + b"\nendstream"
        font_file_num = self._add_obj(font_file_content)

        # Font descriptor
        flags = 32  # Nonsymbolic
        if ttf.is_fixed_pitch:
            flags |= 1
        if ttf.italic_angle != 0:
            flags |= 64
        scale = 1000 / ttf.units_per_em
        desc_content = (
            f"<< /Type /FontDescriptor\n"
            f"   /FontName /{ttf.ps_name.replace(' ', '')}\n"
            f"   /FontFamily ({ttf.font_family})\n"
            f"   /Flags {flags}\n"
            f"   /FontBBox [{int(ttf.x_min*scale)} {int(ttf.y_min*scale)} {int(ttf.x_max*scale)} {int(ttf.y_max*scale)}]\n"
            f"   /ItalicAngle {ttf.italic_angle}\n"
            f"   /Ascent {int(ttf.ascent*scale)}\n"
            f"   /Descent {int(ttf.descent*scale)}\n"
            f"   /CapHeight {int(ttf.cap_height*scale)}\n"
            f"   /StemV 80\n"
            f"   /FontFile2 {font_file_num} 0 R\n"
            f">>"
        ).encode()
        desc_num = self._add_obj(desc_content)

        # Build widths array for used characters (we'll use first 256 + common)
        first_char = 32
        last_char = 255
        widths = []
        for c in range(first_char, last_char + 1):
            w = ttf.char_width(c)
            widths.append(int(w * scale))
        widths_str = " ".join(str(w) for w in widths)

        # Build a ToUnicode CMap for text extraction
        cmap_entries = []
        for c in range(first_char, last_char + 1):
            cmap_entries.append(f"<{c:04X}> <{c:04X}>")
        cmap_stream = (
            "/CIDInit /ProcSet findresource begin\n"
            "12 dict begin\n"
            "begincmap\n"
            "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
            "/CMapName /Adobe-Identity-UCS def\n"
            "/CMapType 2 def\n"
            f"1 begincodespacerange\n<0020> <00FF>\nendcodespacerange\n"
            f"{len(cmap_entries)} beginbfchar\n"
            + "\n".join(cmap_entries) + "\n"
            "endbfchar\n"
            "endcmap\n"
            "CMapName currentdict /CMap defineresource pop\n"
            "end\nend"
        )
        cmap_compressed = zlib.compress(cmap_stream.encode())
        cmap_obj = self._add_obj(
            f"<< /Length {len(cmap_compressed)} /Filter /FlateDecode >>\nstream\n".encode()
            + cmap_compressed + b"\nendstream"
        )

        # Type 1-like font using TrueType
        font_content = (
            f"<< /Type /Font\n"
            f"   /Subtype /TrueType\n"
            f"   /BaseFont /{ttf.ps_name.replace(' ', '')}\n"
            f"   /FirstChar {first_char}\n"
            f"   /LastChar {last_char}\n"
            f"   /Widths [{widths_str}]\n"
            f"   /FontDescriptor {desc_num} 0 R\n"
            f"   /Encoding /WinAnsiEncoding\n"
            f"   /ToUnicode {cmap_obj} 0 R\n"
            f">>"
        ).encode()
        font_num = self._add_obj(font_content)

        self._fonts[tag] = (font_num, ttf, 1000 / ttf.units_per_em)
        self._subset_info[tag] = [font_file_num, ttf, {0}]  # .notdef always kept
        return font_num

    def track_string(self, text: str, font_tag: str):
        """Record GIDs used by `text` so the font subset keeps their glyph data.

        `text` should already have WinAnsi substitutions applied (the bytes that
        will actually appear in the content stream). 0x80-0x9F bytes are resolved
        back to their Unicode codepoints for cmap lookup.
        """
        info = self._subset_info.get(font_tag)
        if info is None:
            return
        _, ttf, used_gids = info
        for ch in text:
            gid = ttf.glyph_id(self._resolve_code(ord(ch)))
            if gid:
                used_gids.add(gid)

    def text_width(self, text: str, font_tag: str, font_size: float) -> float:
        """Calculate width of text string in points (and track GIDs for subsetting)."""
        _, ttf, scale = self._fonts[font_tag]
        info = self._subset_info.get(font_tag)
        used_gids = info[2] if info else None
        total = 0
        for ch in text:
            cp = self._resolve_code(ord(ch))
            total += ttf.char_width(cp) * scale
            if used_gids is not None:
                gid = ttf.glyph_id(cp)
                if gid:
                    used_gids.add(gid)
        return total * font_size / 1000

    def _finalize_subsets(self):
        """Replace placeholder full-font streams with subset bytes."""
        for tag, (font_file_num, ttf, used_gids) in self._subset_info.items():
            subsetter = TTFSubsetter(ttf)
            try:
                subset_bytes = subsetter.subset(used_gids)
            except Exception as e:
                print(f"Warning: subsetting {tag} failed ({e}); embedding full font", file=sys.stderr)
                subset_bytes = ttf.data
            compressed = zlib.compress(subset_bytes)
            new_obj = (
                f"<< /Length {len(compressed)} /Length1 {len(subset_bytes)} /Filter /FlateDecode >>\n"
                f"stream\n"
            ).encode() + compressed + b"\nendstream"
            self._objects[font_file_num - 1] = new_obj

    def add_page(self, content_stream: bytes, width=612, height=792):
        """Add a page. content_stream is raw PDF drawing operators."""
        compressed = zlib.compress(content_stream)
        stream_num = self._add_obj(
            f"<< /Length {len(compressed)} /Filter /FlateDecode >>\nstream\n".encode()
            + compressed + b"\nendstream"
        )
        self._pages.append((stream_num, width, height))

    def write(self, path: str):
        """Serialize the PDF to a file."""
        self._finalize_subsets()
        buf = self._buf
        buf.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")

        # Write all objects
        for i, obj in enumerate(self._objects):
            self._offsets.append(buf.tell())
            buf.write(f"{i+1} 0 obj\n".encode())
            buf.write(obj)
            buf.write(b"\nendobj\n")

        # Build font resource dict
        font_res_parts = []
        for tag, (num, _, _) in self._fonts.items():
            font_res_parts.append(f"/{tag} {num} 0 R")
        font_res = " ".join(font_res_parts)

        # Page objects
        page_obj_nums = []
        pages_obj_num = len(self._objects) + 1 + len(self._pages)  # will be allocated after pages

        for stream_num, w, h in self._pages:
            page_content = (
                f"<< /Type /Page\n"
                f"   /Parent {pages_obj_num} 0 R\n"
                f"   /MediaBox [0 0 {w} {h}]\n"
                f"   /Contents {stream_num} 0 R\n"
                f"   /Resources << /Font << {font_res} >> >>\n"
                f">>"
            ).encode()
            pnum = self._add_obj(page_content)
            self._offsets.append(buf.tell())
            buf.write(f"{pnum} 0 obj\n".encode())
            buf.write(page_content)
            buf.write(b"\nendobj\n")
            page_obj_nums.append(pnum)

        # Pages object
        kids = " ".join(f"{n} 0 R" for n in page_obj_nums)
        pages_content = (
            f"<< /Type /Pages\n"
            f"   /Kids [{kids}]\n"
            f"   /Count {len(page_obj_nums)}\n"
            f">>"
        ).encode()
        actual_pages_num = self._add_obj(pages_content)
        self._offsets.append(buf.tell())
        buf.write(f"{actual_pages_num} 0 obj\n".encode())
        buf.write(pages_content)
        buf.write(b"\nendobj\n")

        # Catalog
        catalog_content = (
            f"<< /Type /Catalog /Pages {actual_pages_num} 0 R >>"
        ).encode()
        catalog_num = self._add_obj(catalog_content)
        self._offsets.append(buf.tell())
        buf.write(f"{catalog_num} 0 obj\n".encode())
        buf.write(catalog_content)
        buf.write(b"\nendobj\n")

        # Cross-reference table
        xref_offset = buf.tell()
        num_objects = len(self._offsets) + 1  # +1 for object 0
        buf.write(f"xref\n0 {num_objects}\n".encode())
        buf.write(b"0000000000 65535 f \n")
        for off in self._offsets:
            buf.write(f"{off:010d} 00000 n \n".encode())

        # Trailer
        buf.write(
            f"trailer\n<< /Size {num_objects} /Root {catalog_num} 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n".encode()
        )

        with open(path, "wb") as f:
            f.write(buf.getvalue())


# ══════════════════════════════════════════════════════════════════════════════
# PART 3: MARKDOWN PARSER
# ══════════════════════════════════════════════════════════════════════════════

class InlineStyle(Enum):
    NORMAL = auto()
    BOLD = auto()
    ITALIC = auto()
    BOLD_ITALIC = auto()
    CODE = auto()
    STRIKETHROUGH = auto()

@dataclass
class TextSpan:
    text: str
    style: InlineStyle = InlineStyle.NORMAL
    link: str = ""

@dataclass
class Paragraph:
    spans: list  # list of TextSpan
    kind: str = "p"  # p, h1-h6, li, blockquote, code, hr, table_row
    indent: int = 0  # nesting level for lists
    list_marker: str = ""  # "bullet" or "1." etc
    code_lang: str = ""

@dataclass
class TableRow:
    cells: list  # list of list[TextSpan]
    is_header: bool = False

@dataclass
class Table:
    rows: list  # list of TableRow
    alignments: list = field(default_factory=list)  # 'l', 'c', 'r' per column

def parse_inline(text: str) -> list:
    """Parse inline markdown (bold, italic, code, strikethrough, links) into TextSpans."""
    spans = []
    # Pattern: code > links > bold+italic > bold > italic > strikethrough
    pattern = re.compile(
        r'`([^`]+)`'                        # inline code
        r'|\[([^\]]*)\]\(([^)]+)\)'         # [text](url)
        r'|\*\*\*(.+?)\*\*\*'              # ***bold italic***
        r'|\*\*(.+?)\*\*'                   # **bold**
        r'|__(.+?)__'                        # __bold__
        r'|\*(.+?)\*'                        # *italic*
        r'|_(.+?)_'                          # _italic_
        r'|~~(.+?)~~'                        # ~~strikethrough~~
    )

    last = 0
    for m in pattern.finditer(text):
        # Text before match
        if m.start() > last:
            spans.append(TextSpan(text[last:m.start()]))

        if m.group(1) is not None:  # code
            spans.append(TextSpan(m.group(1), InlineStyle.CODE))
        elif m.group(2) is not None:  # link
            spans.append(TextSpan(m.group(2), InlineStyle.NORMAL, link=m.group(3)))
        elif m.group(4) is not None:  # bold italic
            spans.append(TextSpan(m.group(4), InlineStyle.BOLD_ITALIC))
        elif m.group(5) is not None:  # bold **
            spans.append(TextSpan(m.group(5), InlineStyle.BOLD))
        elif m.group(6) is not None:  # bold __
            spans.append(TextSpan(m.group(6), InlineStyle.BOLD))
        elif m.group(7) is not None:  # italic *
            spans.append(TextSpan(m.group(7), InlineStyle.ITALIC))
        elif m.group(8) is not None:  # italic _
            spans.append(TextSpan(m.group(8), InlineStyle.ITALIC))
        elif m.group(9) is not None:  # strikethrough
            spans.append(TextSpan(m.group(9), InlineStyle.STRIKETHROUGH))
        last = m.end()

    if last < len(text):
        spans.append(TextSpan(text[last:]))

    return spans if spans else [TextSpan(text)]


def parse_markdown(text: str):
    """Parse markdown text into a list of block elements (Paragraph, Table)."""
    lines = text.split("\n")
    blocks = []
    i = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Empty line
        if not stripped:
            i += 1
            continue

        # Horizontal rule
        if re.match(r'^(\*{3,}|-{3,}|_{3,})\s*$', stripped):
            blocks.append(Paragraph([], kind="hr"))
            i += 1
            continue

        # Heading
        hm = re.match(r'^(#{1,6})\s+(.+?)(?:\s+#+\s*)?$', stripped)
        if hm:
            level = len(hm.group(1))
            blocks.append(Paragraph(parse_inline(hm.group(2)), kind=f"h{level}"))
            i += 1
            continue

        # Code block
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1  # skip closing ```
            code_text = "\n".join(code_lines)
            blocks.append(Paragraph([TextSpan(code_text, InlineStyle.CODE)], kind="code", code_lang=lang))
            continue

        # Table
        if "|" in stripped and i + 1 < len(lines) and re.match(r'\s*\|?\s*[-:]+[-|: ]+\s*$', lines[i+1].strip()):
            table = _parse_table(lines, i)
            if table:
                blocks.append(table)
                # Skip past table lines
                while i < len(lines) and "|" in lines[i].strip():
                    i += 1
                continue

        # Blockquote
        if stripped.startswith(">"):
            quote_text = re.sub(r'^>\s?', '', stripped)
            blocks.append(Paragraph(parse_inline(quote_text), kind="blockquote"))
            i += 1
            continue

        # Unordered list
        lm = re.match(r'^(\s*)([-*+])\s+(.+)$', line)
        if lm:
            indent = len(lm.group(1)) // 2
            blocks.append(Paragraph(parse_inline(lm.group(3)), kind="li", indent=indent, list_marker="bullet"))
            i += 1
            continue

        # Ordered list
        lm = re.match(r'^(\s*)(\d+)[.)]\s+(.+)$', line)
        if lm:
            indent = len(lm.group(1)) // 2
            blocks.append(Paragraph(parse_inline(lm.group(3)), kind="li", indent=indent, list_marker=lm.group(2) + "."))
            i += 1
            continue

        # Regular paragraph — respect trailing `  ` as hard line breaks
        para_lines = []
        while True:
            raw_line = lines[i] if i < len(lines) else ""
            content = raw_line.strip()
            if not content:
                break
            if _is_block_start(raw_line) and para_lines:
                break
            para_lines.append(content)
            has_hard_break = raw_line.rstrip("\n").endswith("  ")
            i += 1
            if has_hard_break:
                # Emit this chunk as its own tight paragraph
                blocks.append(Paragraph(parse_inline(" ".join(para_lines)), kind="p_tight"))
                para_lines = []
                continue
            if i >= len(lines):
                break
        if para_lines:
            blocks.append(Paragraph(parse_inline(" ".join(para_lines)), kind="p"))

    return blocks


def _is_block_start(line):
    s = line.strip()
    if not s:
        return True
    if re.match(r'^#{1,6}\s', s):
        return True
    if re.match(r'^(\*{3,}|-{3,}|_{3,})\s*$', s):
        return True
    if s.startswith("```"):
        return True
    if s.startswith(">"):
        return True
    if re.match(r'^[-*+]\s', s):
        return True
    if re.match(r'^\d+[.)]\s', s):
        return True
    if "|" in s:
        return True
    return False


def _parse_table(lines, start):
    """Parse a GFM table starting at line index `start`."""
    def split_row(line):
        line = line.strip()
        if line.startswith("|"):
            line = line[1:]
        if line.endswith("|"):
            line = line[:-1]
        return [c.strip() for c in line.split("|")]

    header_cells = split_row(lines[start])
    sep_cells = split_row(lines[start + 1])

    alignments = []
    for c in sep_cells:
        c = c.strip()
        if c.startswith(":") and c.endswith(":"):
            alignments.append("c")
        elif c.endswith(":"):
            alignments.append("r")
        else:
            alignments.append("l")

    rows = [TableRow([parse_inline(c) for c in header_cells], is_header=True)]

    i = start + 2
    while i < len(lines) and "|" in lines[i].strip() and lines[i].strip():
        cells = split_row(lines[i])
        # Pad if fewer cells than header
        while len(cells) < len(header_cells):
            cells.append("")
        rows.append(TableRow([parse_inline(c) for c in cells], is_header=False))
        i += 1

    return Table(rows, alignments)


# ══════════════════════════════════════════════════════════════════════════════
# PART 4: PDF RENDERER
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class Theme:
    """Typography and layout settings — Typora GitHub theme.
    Typora 11px CSS = 8.25pt PDF (CSS px * 0.75 = pt).
    GitHub theme uses system sans-serif, compact spacing."""
    # Page (A4: 595.28 x 841.89 pt)
    page_width: float = 595.28
    page_height: float = 841.89
    margin_top: float = 113      # ~40mm
    margin_bottom: float = 42
    margin_left: float = 42
    margin_right: float = 42

    # Fonts (sizes in pt) — 11 CSS px = 8.25pt
    # GitHub theme heading ratios: h1=2em, h2=1.5em, h3=1.25em, h4=1em
    body_size: float = 8.25
    h1_size: float = 16.5       # 2em
    h2_size: float = 12.4       # 1.5em
    h3_size: float = 10.3       # 1.25em
    h4_size: float = 8.25       # 1em (bold differentiates)
    h5_size: float = 8.25
    code_size: float = 7.0      # 85% of body
    table_size: float = 7.5
    table_header_size: float = 7.5
    footer_size: float = 6.5

    # Spacing (tight like GitHub theme / Typora)
    line_height: float = 1.5
    para_spacing: float = 4
    heading_spacing_before: float = 10
    heading_spacing_after: float = 3
    list_indent: float = 14
    blockquote_indent: float = 12

    # Colors (RGB 0-1) — Typora clean-light theme
    text_color: tuple = (0.173, 0.243, 0.314)     # #2c3e50
    heading_color: tuple = (0.173, 0.243, 0.314)  # #2c3e50
    h2_color: tuple = (0.369, 0.620, 0.839)       # #5e9ed6 — accent blue
    h3_color: tuple = (0.149, 0.651, 0.604)       # #26a69a — accent teal
    muted_color: tuple = (0.565, 0.643, 0.682)    # #90a4ae
    link_color: tuple = (0.369, 0.620, 0.839)     # #5e9ed6
    code_bg: tuple = (0.973, 0.973, 0.973)        # #f8f8f8
    table_header_bg: tuple = (0.961, 0.961, 0.961) # #f5f5f5
    table_stripe_bg: tuple = (0.961, 0.961, 0.961) # #f5f5f5 — same as header for clean look
    border_color: tuple = (0.878, 0.878, 0.878)   # #e0e0e0
    rule_color: tuple = (0.878, 0.878, 0.878)     # #e0e0e0


class PDFRenderer:
    """Renders parsed markdown blocks to PDF pages."""

    def __init__(self, writer: PDFWriter, theme: Theme = None):
        self.w = writer
        self.t = theme or Theme()
        self._pages_content = []
        self._current_page = io.BytesIO()
        self._y = self.t.page_height - self.t.margin_top
        self._page_num = 0
        self._total_pages = 0
        self._content_width = self.t.page_width - self.t.margin_left - self.t.margin_right
        self._fonts_loaded = False
        self._load_fonts()

    def _load_fonts(self):
        """Load fonts — prefer Segoe UI (Windows) for GitHub theme look."""
        win_fonts = Path("/mnt/c/Windows/Fonts")
        dejavu = Path("/usr/share/fonts/truetype/dejavu")

        if (win_fonts / "segoeui.ttf").exists():
            # Segoe UI — exact match for Typora GitHub theme on Windows
            font_paths = {
                "F1": win_fonts / "segoeui.ttf",       # Regular
                "F2": win_fonts / "segoeuib.ttf",      # Bold
                "F3": win_fonts / "segoeuii.ttf",      # Italic
                "F4": win_fonts / "segoeuib.ttf",      # Bold Italic (no BI variant)
                "F5": dejavu / "DejaVuSansMono.ttf",   # Mono (Segoe has no mono)
                "F6": dejavu / "DejaVuSansMono-Bold.ttf",
            }
        else:
            font_paths = {
                "F1": dejavu / "DejaVuSans.ttf",
                "F2": dejavu / "DejaVuSans-Bold.ttf",
                "F3": dejavu / "DejaVuSans.ttf",
                "F4": dejavu / "DejaVuSans-Bold.ttf",
                "F5": dejavu / "DejaVuSansMono.ttf",
                "F6": dejavu / "DejaVuSansMono-Bold.ttf",
            }

        for tag, path in font_paths.items():
            if path.exists():
                ttf = TTFFont(str(path))
                self.w.embed_font(tag, ttf)
            else:
                print(f"Warning: Font not found: {path}", file=sys.stderr)

        self._fonts_loaded = True

    def _font_for_style(self, style: InlineStyle) -> str:
        """Return font tag for a given inline style."""
        if style == InlineStyle.BOLD:
            return "F2"
        elif style == InlineStyle.ITALIC:
            return "F3"
        elif style == InlineStyle.BOLD_ITALIC:
            return "F4"
        elif style == InlineStyle.CODE:
            return "F5"
        else:
            return "F1"

    def _text_width(self, text, font_tag, size):
        # Normalize unicode the same way _pdf_escape does for consistent widths
        text = text.replace('\u2014', '\x97').replace('\u2013', '\x96')
        text = text.replace('\u2018', '\x91').replace('\u2019', '\x92')
        text = text.replace('\u201c', '\x93').replace('\u201d', '\x94')
        text = text.replace('\u2192', '->').replace('\u2190', '<-')
        return self.w.text_width(text, font_tag, size)

    def _new_page(self):
        """Finalize current page and start a new one."""
        if self._current_page.tell() > 0:
            self._pages_content.append(self._current_page.getvalue())
        self._current_page = io.BytesIO()
        self._y = self.t.page_height - self.t.margin_top
        self._page_num += 1
        # Clip to content area — prevents any content bleeding outside margins
        cx = self.t.margin_left - 2
        cy = self.t.margin_bottom - 2
        cw = self.t.page_width - self.t.margin_left - self.t.margin_right + 4
        ch = self.t.page_height - self.t.margin_top - self.t.margin_bottom + 4
        self._cmd(f"q {cx:.2f} {cy:.2f} {cw:.2f} {ch:.2f} re W n")

    def _ensure_space(self, needed):
        """Start a new page if not enough vertical space."""
        if self._y - needed < self.t.margin_bottom:
            self._new_page()

    def _cmd(self, text):
        """Write a PDF content stream command."""
        if isinstance(text, str):
            text = text.encode("latin-1", errors="replace")
        self._current_page.write(text + b"\n")

    def _set_color(self, rgb):
        self._cmd(f"{rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} rg")

    def _set_stroke_color(self, rgb):
        self._cmd(f"{rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} RG")

    _WINANSI_SUBS = {
        '\u2014': '\x97',  # em-dash —
        '\u2013': '\x96',  # en-dash –
        '\u2018': '\x91',  # left single quote '
        '\u2019': '\x92',  # right single quote '
        '\u201c': '\x93',  # left double quote "
        '\u201d': '\x94',  # right double quote "
        '\u2026': '\x85',  # ellipsis …
        '\u2022': '\x95',  # bullet •
        '\u2122': '\x99',  # trademark ™
        '\u00a0': ' ',     # non-breaking space
        '\u2192': '->',    # right arrow →
        '\u2190': '<-',    # left arrow ←
    }

    def _winansi_substitute(self, text):
        """Apply Unicode → WinAnsi byte substitutions (no backslash escaping)."""
        for uni, win in self._WINANSI_SUBS.items():
            text = text.replace(uni, win)
        return text

    def _pdf_escape(self, text):
        """Escape text for PDF string, mapping Unicode to WinAnsiEncoding."""
        text = self._winansi_substitute(text)
        text = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        return text

    def _draw_rect(self, x, y, w, h, fill_rgb):
        """Draw a filled rectangle."""
        self._set_color(fill_rgb)
        self._cmd(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re f")

    def _draw_line(self, x1, y1, x2, y2, color, width=0.5):
        """Draw a line."""
        self._set_stroke_color(color)
        self._cmd(f"{width:.2f} w")
        self._cmd(f"{x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S")

    def _draw_text(self, x, y, text, font_tag, size, color=None):
        """Draw a text string at (x, y)."""
        if color:
            self._set_color(color)
        substituted = self._winansi_substitute(text)
        self.w.track_string(substituted, font_tag)
        escaped = substituted.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        self._cmd("BT")
        self._cmd(f"/{font_tag} {size:.1f} Tf")
        self._cmd(f"{x:.2f} {y:.2f} Td")
        self._cmd(f"({escaped}) Tj")
        self._cmd("ET")

    def _wrap_spans(self, spans, font_size, max_width, code_font=False):
        """Word-wrap a list of TextSpans. Returns list of lines, each a list of (text, font_tag, width)."""
        lines = []
        current_line = []
        current_width = 0

        for span in spans:
            font_tag = "F5" if code_font else self._font_for_style(span.style)
            sz = font_size

            words = span.text.split(" ") if span.style != InlineStyle.CODE else [span.text]
            for wi, word in enumerate(words):
                if wi > 0:
                    word = " " + word
                w = self._text_width(word, font_tag, sz)
                if current_width + w > max_width and current_line:
                    lines.append(current_line)
                    current_line = []
                    current_width = 0
                    if word.startswith(" "):
                        word = word[1:]
                        w = self._text_width(word, font_tag, sz)
                current_line.append((word, font_tag, span.style, span.link))
                current_width += w

        if current_line:
            lines.append(current_line)
        return lines

    def _render_spans_at(self, x, y, line_parts, font_size, default_color=None):
        """Render a single wrapped line of span parts at position."""
        color = default_color or self.t.text_color
        cx = x
        for text, font_tag, style, link in line_parts:
            if style == InlineStyle.CODE:
                # Code background
                w = self._text_width(text, font_tag, font_size)
                self._draw_rect(cx - 1, y - 2, w + 2, font_size + 2, self.t.code_bg)
                self._draw_text(cx, y, text, font_tag, font_size, self.t.text_color)
                cx += w
            elif style == InlineStyle.STRIKETHROUGH:
                w = self._text_width(text, font_tag, font_size)
                self._draw_text(cx, y, text, "F1", font_size, self.t.muted_color)
                # Strikethrough line
                strike_y = y + font_size * 0.3
                self._draw_line(cx, strike_y, cx + w, strike_y, self.t.muted_color, 0.5)
                cx += w
            else:
                use_color = self.t.link_color if link else color
                if style in (InlineStyle.BOLD, InlineStyle.BOLD_ITALIC):
                    use_color = self.t.heading_color if not link else use_color
                self._draw_text(cx, y, text, font_tag, font_size, use_color)
                cx += self._text_width(text, font_tag, font_size)

    def _render_paragraph(self, para: Paragraph):
        """Render a paragraph block."""
        font_size = self.t.body_size
        color = self.t.text_color
        spacing_before = self.t.para_spacing
        spacing_after = self.t.para_spacing
        x_offset = self.t.margin_left

        kind = para.kind

        # Heading sizes
        if kind.startswith("h") and kind != "hr":
            level = int(kind[1])
            sizes = [self.t.h1_size, self.t.h2_size, self.t.h3_size, self.t.h4_size, self.t.h5_size, self.t.h5_size]
            font_size = sizes[level - 1]
            # Clean-light theme: H2=blue, H3=teal, others=primary
            if level == 2:
                color = self.t.h2_color
            elif level == 3:
                color = self.t.h3_color
            else:
                color = self.t.heading_color
            spacing_before = self.t.heading_spacing_before
            spacing_after = self.t.heading_spacing_after
            # Make heading text bold (H1 extra bold via weight 700)
            for span in para.spans:
                if span.style == InlineStyle.NORMAL:
                    span.style = InlineStyle.BOLD

        elif kind == "p_tight":
            # Hard line break (trailing `  `) — no spacing between lines
            spacing_before = 0
            spacing_after = 0

        elif kind == "li":
            x_offset += self.t.list_indent * (para.indent + 1)
            spacing_before = 1
            spacing_after = 1

        elif kind == "blockquote":
            x_offset += self.t.blockquote_indent
            color = self.t.muted_color

        elif kind == "code":
            self._render_code_block(para)
            return

        elif kind == "hr":
            self._ensure_space(12)
            self._y -= 6
            lx = self.t.margin_left
            rx = self.t.page_width - self.t.margin_right
            self._draw_line(lx, self._y, rx, self._y, self.t.rule_color, 0.5)
            self._y -= 6
            return

        max_width = self.t.page_width - self.t.margin_right - x_offset
        lines = self._wrap_spans(para.spans, font_size, max_width)
        line_h = font_size * self.t.line_height
        total_height = len(lines) * line_h + spacing_before + spacing_after

        self._ensure_space(min(total_height, line_h * 3 + spacing_before))
        self._y -= spacing_before

        # List marker
        if kind == "li":
            marker_x = x_offset - 12
            if para.list_marker == "bullet":
                # Draw bullet dot
                bullet_y = self._y - font_size * 0.65
                r = 1.8
                self._set_color(self.t.text_color)
                self._cmd(f"{marker_x:.2f} {bullet_y:.2f} {r:.1f} {r:.1f} re f")
            else:
                self._draw_text(marker_x - 4, self._y - font_size, para.list_marker, "F1", font_size, self.t.text_color)

        for line_parts in lines:
            if self._y - line_h < self.t.margin_bottom:
                self._new_page()
                # Re-apply minimal spacing on new page
                if kind.startswith("h") and kind != "hr":
                    self._y -= 4
            self._y -= font_size
            self._render_spans_at(x_offset, self._y, line_parts, font_size, color)
            self._y -= line_h - font_size

        # Blockquote left bar
        if kind == "blockquote":
            bar_x = self.t.margin_left + 8
            bar_top = self._y + total_height - spacing_before
            bar_bottom = self._y + spacing_after
            self._draw_line(bar_x, bar_top, bar_x, bar_bottom, self.t.border_color, 2)

        # Heading underline — clean-light: H1 2px, H2 1px
        if kind == "h1":
            self._draw_line(self.t.margin_left, self._y, self.t.page_width - self.t.margin_right, self._y, self.t.border_color, 1.5)
            self._y -= 4
        elif kind == "h2":
            self._draw_line(self.t.margin_left, self._y, self.t.page_width - self.t.margin_right, self._y, self.t.border_color, 0.75)
            self._y -= 3

        self._y -= spacing_after

    def _render_code_block(self, para: Paragraph):
        """Render a fenced code block with background."""
        code_text = para.spans[0].text if para.spans else ""
        font_size = self.t.code_size
        line_h = font_size * 1.5
        padding = 8
        code_lines = code_text.split("\n")

        # Use pygments if available
        if HAS_PYGMENTS and para.code_lang:
            try:
                lexer = get_lexer_by_name(para.code_lang)
            except:
                lexer = TextLexer()
            tokens = list(lexer.get_tokens(code_text))
            self._render_highlighted_code(tokens, font_size, line_h, padding, len(code_lines))
            return

        total_h = len(code_lines) * line_h + padding * 2
        self._ensure_space(min(total_h, line_h * 5))
        self._y -= 4  # spacing before

        block_top = self._y
        x = self.t.margin_left
        w = self._content_width

        for i, cl in enumerate(code_lines):
            self._ensure_space(line_h + padding)
            if i == 0 or self._y == self.t.page_height - self.t.margin_top:
                # Draw background for visible portion
                remaining = len(code_lines) - i
                bg_h = min(remaining * line_h + padding * 2, self._y - self.t.margin_bottom)
                self._draw_rect(x, self._y - bg_h + padding, w, bg_h, self.t.code_bg)
                # Border
                self._set_stroke_color(self.t.border_color)
                self._cmd(f"0.5 w {x:.2f} {self._y - bg_h + padding:.2f} {w:.2f} {bg_h:.2f} re S")

            self._y -= line_h
            self._draw_text(x + padding, self._y, cl[:120], "F5", font_size, self.t.text_color)

        self._y -= padding + 4

    def _render_highlighted_code(self, tokens, font_size, line_h, padding, num_lines):
        """Render pygments-highlighted code."""
        # Color map for common token types
        colors = {
            Token.Keyword: (0.0, 0.0, 0.8),
            Token.Keyword.Constant: (0.0, 0.0, 0.8),
            Token.Keyword.Declaration: (0.0, 0.0, 0.8),
            Token.Keyword.Namespace: (0.0, 0.0, 0.8),
            Token.Keyword.Type: (0.0, 0.44, 0.0),
            Token.Name.Builtin: (0.0, 0.44, 0.0),
            Token.Name.Function: (0.0, 0.0, 1.0),
            Token.Name.Class: (0.0, 0.0, 1.0),
            Token.Name.Decorator: (0.6, 0.2, 0.0),
            Token.String: (0.73, 0.13, 0.13),
            Token.String.Doc: (0.73, 0.13, 0.13),
            Token.String.Interpol: (0.73, 0.13, 0.13),
            Token.Number: (0.4, 0.0, 0.8),
            Token.Number.Integer: (0.4, 0.0, 0.8),
            Token.Number.Float: (0.4, 0.0, 0.8),
            Token.Comment: (0.4, 0.4, 0.4),
            Token.Comment.Single: (0.4, 0.4, 0.4),
            Token.Comment.Multiline: (0.4, 0.4, 0.4),
            Token.Operator: (0.4, 0.4, 0.4),
            Token.Punctuation: (0.3, 0.3, 0.3),
        }

        total_h = num_lines * line_h + padding * 2
        self._ensure_space(min(total_h, line_h * 5))
        self._y -= 8

        x = self.t.margin_left
        w = self._content_width
        bg_h = min(total_h, self._y - self.t.margin_bottom)
        self._draw_rect(x, self._y - bg_h + padding, w, bg_h, self.t.code_bg)
        self._set_stroke_color(self.t.border_color)
        self._cmd(f"0.5 w {x:.2f} {self._y - bg_h + padding:.2f} {w:.2f} {bg_h:.2f} re S")

        cx = x + padding
        self._y -= line_h

        for ttype, value in tokens:
            color = self.t.text_color
            for tt in type(ttype).__mro__:
                if tt in colors:
                    color = colors[tt]
                    break

            parts = value.split("\n")
            for pi, part in enumerate(parts):
                if pi > 0:
                    self._y -= line_h
                    self._ensure_space(line_h)
                    cx = x + padding
                if part:
                    self._draw_text(cx, self._y, part[:120], "F5", font_size, color)
                    cx += self._text_width(part, "F5", font_size)

        self._y -= padding + 4

    def _render_table(self, table: Table):
        """Render a GFM table."""
        if not table.rows:
            return

        num_cols = len(table.rows[0].cells)
        if num_cols == 0:
            return

        font_size = self.t.table_size
        header_size = self.t.table_header_size
        cell_pad_x = 4
        cell_pad_y = 2.5
        line_h = font_size * 1.35

        # Calculate column widths: guarantee header fits, distribute surplus to content-heavy cols
        available = self._content_width

        # Step 1: Measure natural (unwrapped) width per column
        col_natural = [0.0] * num_cols
        col_header_w = [0.0] * num_cols
        for row in table.rows:
            for ci, cell_spans in enumerate(row.cells[:num_cols]):
                text = "".join(s.text for s in cell_spans)
                sz = header_size if row.is_header else font_size
                ftag = "F2" if row.is_header else "F1"
                w = self._text_width(text, ftag, sz) + cell_pad_x * 2
                col_natural[ci] = max(col_natural[ci], w)
                if row.is_header:
                    col_header_w[ci] = w

        # Step 2: Each column gets at least its header width (min floor)
        min_col = 40.0  # absolute minimum even for empty headers
        col_min = [max(hw, min_col) for hw in col_header_w]

        # Step 3: Allocate — give each column its minimum, then distribute remainder
        total_min = sum(col_min)
        if total_min >= available:
            # All columns at minimum, scale down proportionally
            scale = available / total_min
            col_widths = [m * scale for m in col_min]
        else:
            # Each column starts at its minimum
            col_widths = list(col_min)
            remainder = available - total_min
            # Extra need: how much each column wants beyond its minimum
            extra_need = [max(0, col_natural[ci] - col_min[ci]) for ci in range(num_cols)]
            total_extra_need = sum(extra_need)
            if total_extra_need > 0:
                # Distribute remainder proportionally to how much each column wants
                for ci in range(num_cols):
                    share = remainder * (extra_need[ci] / total_extra_need)
                    col_widths[ci] += share
            else:
                # All columns fit within minimums — distribute evenly
                for ci in range(num_cols):
                    col_widths[ci] += remainder / num_cols

        self._y -= 4  # spacing before table

        for ri, row in enumerate(table.rows):
            sz = header_size if row.is_header else font_size

            # Calculate row height (multi-line cells)
            row_lines = []
            max_lines = 1
            for ci, cell_spans in enumerate(row.cells[:num_cols]):
                cw = col_widths[ci] - cell_pad_x * 2
                wrapped = self._wrap_spans(cell_spans, sz, max(cw, 30))
                row_lines.append(wrapped)
                max_lines = max(max_lines, len(wrapped))

            row_h = max_lines * line_h + cell_pad_y * 2
            if self._y - row_h < self.t.margin_bottom:
                self._new_page()
                self._y -= 2  # small top padding on new page

            x = self.t.margin_left
            cell_top = self._y

            # Row background — header + alternating stripes
            if row.is_header:
                self._draw_rect(x, cell_top - row_h, available, row_h, self.t.table_header_bg)
            elif ri % 2 == 0:
                self._draw_rect(x, cell_top - row_h, available, row_h, self.t.table_stripe_bg)

            # Cell contents
            for ci in range(num_cols):
                if ci < len(row_lines):
                    wrapped = row_lines[ci]
                else:
                    wrapped = []

                cx = x + cell_pad_x
                cy = cell_top - cell_pad_y - sz

                align = table.alignments[ci] if ci < len(table.alignments) else "l"

                for wline in wrapped:
                    # Calculate line width for alignment
                    lw = sum(self._text_width(t, ft, sz) for t, ft, _, _ in wline)
                    cell_inner_w = col_widths[ci] - cell_pad_x * 2

                    ax = cx
                    if align == "c":
                        ax = cx + (cell_inner_w - lw) / 2
                    elif align == "r":
                        ax = cx + cell_inner_w - lw

                    color = self.t.heading_color if row.is_header else self.t.text_color
                    self._render_spans_at(ax, cy, wline, sz, color)
                    cy -= line_h

                x += col_widths[ci]

            # Borders — clean-light: full grid (1px all cells)
            self._set_stroke_color(self.t.border_color)
            self._cmd("0.5 w")
            # Horizontal lines (top + bottom of row)
            if ri == 0:
                self._cmd(f"{self.t.margin_left:.2f} {cell_top:.2f} m {self.t.margin_left + available:.2f} {cell_top:.2f} l S")
            self._cmd(f"{self.t.margin_left:.2f} {cell_top - row_h:.2f} m {self.t.margin_left + available:.2f} {cell_top - row_h:.2f} l S")
            # Vertical lines
            vx = self.t.margin_left
            for ci in range(num_cols + 1):
                self._cmd(f"{vx:.2f} {cell_top:.2f} m {vx:.2f} {cell_top - row_h:.2f} l S")
                if ci < num_cols:
                    vx += col_widths[ci]

            self._y = cell_top - row_h

        self._y -= 4  # spacing after table

    def render(self, blocks):
        """Render all blocks to PDF pages."""
        self._new_page()

        for block in blocks:
            if isinstance(block, Table):
                self._render_table(block)
            elif isinstance(block, Paragraph):
                self._render_paragraph(block)

        # Finalize last page
        if self._current_page.tell() > 0:
            self._pages_content.append(self._current_page.getvalue())

        self._total_pages = len(self._pages_content)

        # Add page numbers
        for i, content in enumerate(self._pages_content):
            page_num_text = f"{i + 1}"
            # Create a new stream with the page number footer
            footer = io.BytesIO()
            footer.write(content)
            # Page number centered at bottom
            num_w = self._text_width(page_num_text, "F1", self.t.footer_size)
            nx = (self.t.page_width - num_w) / 2
            ny = self.t.margin_bottom / 2
            footer.write(f"\nBT /{self._font_for_style(InlineStyle.NORMAL)} {self.t.footer_size:.1f} Tf ".encode())
            footer.write(f"{self.t.muted_color[0]:.3f} {self.t.muted_color[1]:.3f} {self.t.muted_color[2]:.3f} rg ".encode())
            footer.write(f"{nx:.2f} {ny:.2f} Td ({page_num_text}) Tj ET".encode())

            self.w.add_page(footer.getvalue())


# ══════════════════════════════════════════════════════════════════════════════
# PART 5: MAIN
# ══════════════════════════════════════════════════════════════════════════════

def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print("Usage: python3 md2pdf.py <input.md> [output.pdf]")
        sys.exit(0)

    input_path = sys.argv[1]
    if len(sys.argv) >= 3:
        output_path = sys.argv[2]
    else:
        output_path = os.path.splitext(input_path)[0] + ".pdf"

    print(f"Reading: {input_path}")
    with open(input_path, "r", encoding="utf-8") as f:
        md_text = f.read()

    blocks = parse_markdown(md_text)
    print(f"Parsed: {len(blocks)} blocks")

    writer = PDFWriter()
    renderer = PDFRenderer(writer)
    renderer.render(blocks)

    writer.write(output_path)
    print(f"Done: {output_path} ({os.path.getsize(output_path):,} bytes)")


if __name__ == "__main__":
    main()
