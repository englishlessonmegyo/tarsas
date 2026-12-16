"""Generate a crisp Santa Claus icon (santa.ico) and Windows x64 COFF resource (.syso)
using only Python standard library so Go embeds the Santa icon directly into the .exe.
"""

from __future__ import annotations

import os
import struct
import zlib

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def _encode_rgba_png(size: int, pixels: list[tuple[int, int, int, int]]) -> bytes:
    raw = bytearray()
    for y in range(size):
        raw.append(0)  # filter type 0
        row_start = y * size
        for x in range(size):
            r, g, b, a = pixels[row_start + x]
            raw.extend((r, g, b, a))
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), 9)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def _render_santa_rgba(size: int) -> list[tuple[int, int, int, int]]:
    """Render an anti-aliased cute Santa Claus badge icon in [0, 1] normalized space."""
    pixels: list[tuple[int, int, int, int]] = []

    def dist(x1, y1, x2, y2):
        return ((x1 - x2) ** 2 + (y1 - y2) ** 2) ** 0.5

    def blend(bg, fg, alpha):
        a = max(0.0, min(1.0, alpha))
        return (
            int(bg[0] * (1 - a) + fg[0] * a),
            int(bg[1] * (1 - a) + fg[1] * a),
            int(bg[2] * (1 - a) + fg[2] * a),
            max(bg[3], int(255 * a)),
        )

    for py in range(size):
        for px in range(size):
            # 2x2 supersampling for crisp smooth edges
            ar = ag = ab = aa = 0.0
            for sy in (0.25, 0.75):
                for sx in (0.25, 0.75):
                    u = (px + sx) / size
                    v = (py + sy) / size

                    col = (0, 0, 0, 0)
                    dc = dist(u, v, 0.5, 0.5)
                    # Circular festive green badge with white + gold border
                    if dc <= 0.48:
                        if dc > 0.44:
                            col = (255, 255, 255, 255)
                        elif dc > 0.415:
                            col = (245, 158, 11, 255)
                        else:
                            # Rich pine green background
                            col = (22, 108, 48, 255)

                        # Red Santa suit shoulders at bottom
                        if v > 0.72 and dist(u, v, 0.5, 0.98) < 0.36:
                            col = (212, 20, 46, 255)
                            if abs(u - 0.5) < 0.045:
                                col = (255, 250, 240, 255)

                        # Warm face oval
                        fx = (u - 0.5) / 0.23
                        fy = (v - 0.52) / 0.21
                        if fx * fx + fy * fy <= 1.0:
                            col = (255, 212, 178, 255)

                        # Fluffy white beard (overlapping circles around chin)
                        beard = (
                            dist(u, v, 0.50, 0.71) < 0.20
                            or dist(u, v, 0.35, 0.65) < 0.13
                            or dist(u, v, 0.65, 0.65) < 0.13
                            or dist(u, v, 0.42, 0.77) < 0.12
                            or dist(u, v, 0.58, 0.77) < 0.12
                        )
                        if beard:
                            col = (250, 250, 252, 255)

                        # Rosy cheeks
                        if dist(u, v, 0.37, 0.54) < 0.048 or dist(u, v, 0.63, 0.54) < 0.048:
                            col = (252, 148, 148, 255)

                        # White mustache puffs
                        if dist(u, v, 0.43, 0.61) < 0.078 or dist(u, v, 0.57, 0.61) < 0.078:
                            col = (255, 255, 255, 255)

                        # Cheerful red nose
                        if dist(u, v, 0.50, 0.55) < 0.052:
                            col = (232, 34, 52, 255)

                        # Sparkling eyes
                        if dist(u, v, 0.41, 0.46) < 0.028 or dist(u, v, 0.59, 0.46) < 0.028:
                            col = (28, 25, 23, 255)
                        if dist(u, v, 0.403, 0.452) < 0.009 or dist(u, v, 0.583, 0.452) < 0.009:
                            col = (255, 255, 255, 255)

                        # Red Santa hat cone (tilted slightly right)
                        if 0.14 <= v <= 0.38:
                            t = (v - 0.14) / 0.24
                            cx = 0.58 - t * 0.08
                            half_w = 0.04 + t * 0.24
                            if abs(u - cx) <= half_w:
                                col = (225, 28, 52, 255)
                        # Hat flop tip + pom-pom
                        if dist(u, v, 0.70, 0.23) < 0.085 and v < 0.28:
                            col = (225, 28, 52, 255)
                        if dist(u, v, 0.75, 0.27) < 0.068:
                            col = (255, 255, 255, 255)

                        # Fluffy white hat brim
                        if (
                            (0.26 <= u <= 0.74 and 0.33 <= v <= 0.41)
                            or dist(u, v, 0.29, 0.37) < 0.055
                            or dist(u, v, 0.40, 0.36) < 0.060
                            or dist(u, v, 0.50, 0.36) < 0.062
                            or dist(u, v, 0.60, 0.36) < 0.060
                            or dist(u, v, 0.71, 0.37) < 0.055
                        ):
                            col = (255, 255, 255, 255)

                    ar += col[0] * (col[3] / 255.0)
                    ag += col[1] * (col[3] / 255.0)
                    ab += col[2] * (col[3] / 255.0)
                    aa += col[3] / 255.0

            if aa > 0:
                pixels.append((
                    min(255, int(ar / aa)),
                    min(255, int(ag / aa)),
                    min(255, int(ab / aa)),
                    min(255, int((aa / 4.0) * 255)),
                ))
            else:
                pixels.append((0, 0, 0, 0))
    return pixels


def build_ico(png64: bytes, png32: bytes) -> bytes:
    header = struct.pack("<HHH", 0, 1, 2)
    off1 = 6 + 16 * 2
    off2 = off1 + len(png64)
    ent1 = struct.pack("<BBBBHHII", 64, 64, 0, 0, 1, 32, len(png64), off1)
    ent2 = struct.pack("<BBBBHHII", 32, 32, 0, 0, 1, 32, len(png32), off2)
    return header + ent1 + ent2 + png64 + png32


def build_rsrc_syso_amd64(png64: bytes, png32: bytes) -> bytes:
    """Build a valid Windows x86_64 COFF .syso file containing .rsrc RT_ICON + RT_GROUP_ICON."""
    # GRPICONDIR + 2 GRPICONDIRENTRY (14 bytes each)
    grp = struct.pack("<HHH", 0, 1, 2)
    grp += struct.pack("<BBBBHHIH", 64, 64, 0, 0, 1, 32, len(png64), 1)
    grp += struct.pack("<BBBBHHIH", 32, 32, 0, 0, 1, 32, len(png32), 2)

    # Resource directory layout inside .rsrc:
    # 0x00: Root Dir (16B) + 2 entries (16B) -> type 3 (RT_ICON) at 0x20, type 14 (RT_GROUP_ICON) at 0x48
    # 0x20: RT_ICON Dir (16B) + 2 entries (16B) -> ID 1 lang dir at 0x60, ID 2 lang dir at 0x78
    # 0x40: padding 8B -> 0x48: RT_GROUP_ICON Dir (16B) + 1 entry (8B) -> ID 1 lang dir at 0x90
    # 0x60: Lang Dir for Icon 1 (16B + 8B = 24B) -> DataEntry 1 at 0xA8
    # 0x78: Lang Dir for Icon 2 (16B + 8B = 24B) -> DataEntry 2 at 0xB8
    # 0x90: Lang Dir for Group  (16B + 8B = 24B) -> DataEntry 3 at 0xC8
    # 0xA8: DataEntry 1 (16B)
    # 0xB8: DataEntry 2 (16B)
    # 0xC8: DataEntry 3 (16B)
    # 0xD8: Raw data blobs (aligned to 4 bytes)

    def res_dir(n_id: int) -> bytes:
        return struct.pack("<IIHHHH", 0, 0, 0, 0, 0, n_id)

    def dir_entry(ident: int, offset_or_subdir: int, is_subdir: bool) -> bytes:
        val = offset_or_subdir | (0x80000000 if is_subdir else 0)
        return struct.pack("<II", ident, val)

    buf = bytearray(0xD8)
    # Root dir at 0x00
    buf[0x00:0x10] = res_dir(2)
    buf[0x10:0x18] = dir_entry(3, 0x20, True)   # RT_ICON
    buf[0x18:0x20] = dir_entry(14, 0x48, True)  # RT_GROUP_ICON

    # RT_ICON dir at 0x20
    buf[0x20:0x30] = res_dir(2)
    buf[0x30:0x38] = dir_entry(1, 0x60, True)
    buf[0x38:0x40] = dir_entry(2, 0x78, True)

    # RT_GROUP_ICON dir at 0x48
    buf[0x48:0x58] = res_dir(1)
    buf[0x58:0x60] = dir_entry(1, 0x90, True)

    # Lang dirs (English US = 0x0409)
    buf[0x60:0x70] = res_dir(1)
    buf[0x70:0x78] = dir_entry(0x0409, 0xA8, False)

    buf[0x78:0x88] = res_dir(1)
    buf[0x88:0x90] = dir_entry(0x0409, 0xB8, False)

    buf[0x90:0xA0] = res_dir(1)
    buf[0xA0:0xA8] = dir_entry(0x0409, 0xC8, False)

    def append_aligned(blob: bytes) -> int:
        while len(buf) % 4 != 0:
            buf.append(0)
        off = len(buf)
        buf.extend(blob)
        return off

    off_ico1 = append_aligned(png64)
    off_ico2 = append_aligned(png32)
    off_grp = append_aligned(grp)

    # IMAGE_RESOURCE_DATA_ENTRY: OffsetToData (relocated RVA), Size, CodePage, Reserved
    buf[0xA8:0xB8] = struct.pack("<IIII", off_ico1, len(png64), 0, 0)
    buf[0xB8:0xC8] = struct.pack("<IIII", off_ico2, len(png32), 0, 0)
    buf[0xC8:0xD8] = struct.pack("<IIII", off_grp, len(grp), 0, 0)

    rsrc_data = bytes(buf)

    # 3 COFF relocations: IMAGE_REL_AMD64_ADDR32NB (type 3) at 0xA8, 0xB8, 0xC8 referencing symbol index 0 (.rsrc)
    relocs = (
        struct.pack("<IIH", 0xA8, 0, 3)
        + struct.pack("<IIH", 0xB8, 0, 3)
        + struct.pack("<IIH", 0xC8, 0, 3)
    )

    # Symbol table: 1 symbol ".rsrc" (section 1, storage class 3 = IMAGE_SYM_CLASS_STATIC)
    sym_name = b".rsrc\x00\x00\x00"
    symbol = sym_name + struct.pack("<IhHBB", 0, 1, 0, 3, 0)
    string_table = struct.pack("<I", 4)  # empty string table (4 bytes size)

    # COFF File Header (20 bytes) + Section Header (40 bytes)
    ptr_raw_data = 20 + 40
    ptr_relocs = ptr_raw_data + len(rsrc_data)
    ptr_symtab = ptr_relocs + len(relocs)

    coff_header = struct.pack(
        "<HHIIIHH",
        0x8664,      # Machine: AMD64
        1,           # NumberOfSections
        0,           # TimeDateStamp
        ptr_symtab,  # PointerToSymbolTable
        1,           # NumberOfSymbols
        0,           # SizeOfOptionalHeader
        0x0104,      # Characteristics (LINE_NUMS_STRIPPED | 32BIT/BYTES) - standard 0 works too
    )

    sec_header = struct.pack(
        "<8sIIIIIIHHI",
        b".rsrc\x00\x00\x00",
        0,               # VirtualSize (0 in object file)
        0,               # VirtualAddress
        len(rsrc_data),  # SizeOfRawData
        ptr_raw_data,    # PointerToRawData
        ptr_relocs,      # PointerToRelocations
        0,               # PointerToLinenumbers
        3,               # NumberOfRelocations
        0,               # NumberOfLinenumbers
        0x40000040,      # IMAGE_SCN_CNT_INITIALIZED_DATA | IMAGE_SCN_MEM_READ
    )

    return coff_header + sec_header + rsrc_data + relocs + symbol + string_table


def main() -> None:
    png64 = _encode_rgba_png(64, _render_santa_rgba(64))
    png32 = _encode_rgba_png(32, _render_santa_rgba(32))

    ico_path = os.path.join(BASE_DIR, "santa.ico")
    with open(ico_path, "wb") as f:
        f.write(build_ico(png64, png32))

    syso_path = os.path.join(BASE_DIR, "resource_windows_amd64.syso")
    with open(syso_path, "wb") as f:
        f.write(build_rsrc_syso_amd64(png64, png32))

    print(f"Created {ico_path} and {syso_path} (png64={len(png64)}B, png32={len(png32)}B)")


if __name__ == "__main__":
    main()
