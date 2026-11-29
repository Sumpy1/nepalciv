"""Minimal GeoTIFF reader: just enough to pull the /32 overview out of an ESA
WorldCover COG and sample it by (lon, lat).

Scope restrictions (asserted at read time; not a general parser):
 - little-endian classic TIFF (not BigTIFF)
 - a single 8-bit sample per pixel (WorldCover uint8)
 - tiled layout (not stripped)
 - compression: raw (1) or Deflate (8), with optional horizontal predictor (2)
 - ModelTiepoint + ModelPixelScale (axis-aligned geographic grid; no rotation)

Overview policy: iterate the main IFD chain and the first IFD's SubIFDs (tag 330)
and return the smallest-width image whose geographic footprint equals the primary's.
That is the /32 overview for WorldCover v200 (~300 m per pixel instead of 10 m).
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

# TIFF tag numbers we care about.
TAG_WIDTH      = 256
TAG_HEIGHT     = 257
TAG_BITS       = 258
TAG_COMPRESS   = 259
TAG_PHOTO      = 262
TAG_SAMPLES    = 277
TAG_PLANAR     = 284
TAG_PREDICTOR  = 317
TAG_TILE_W     = 322
TAG_TILE_H     = 323
TAG_TILE_OFF   = 324
TAG_TILE_BYTES = 325
TAG_SUB_IFDS   = 330
TAG_PIXELSCALE = 33550
TAG_TIEPOINT   = 33922

TYPE_SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 11: 4, 12: 8}


def _read_ifd(buf: bytes, off: int) -> tuple[dict, int]:
    """Parse one IFD at offset `off`. Return ({tag: value_or_list}, next_ifd_offset)."""
    n = struct.unpack_from("<H", buf, off)[0]
    tags: dict[int, object] = {}
    base = off + 2
    for i in range(n):
        p = base + i * 12
        tag, typ, count = struct.unpack_from("<HHI", buf, p)
        size = TYPE_SIZE.get(typ, 1) * count
        value_field_off = p + 8
        if size <= 4:
            data_off = value_field_off
        else:
            data_off = struct.unpack_from("<I", buf, value_field_off)[0]
        if typ in (3,):     # short
            fmt = f"<{count}H"
        elif typ in (4, 11): # long / float
            fmt = f"<{count}I" if typ == 4 else f"<{count}f"
        elif typ == 12:     # double
            fmt = f"<{count}d"
        elif typ == 5:      # rational (uint32/uint32)
            fmt = f"<{count*2}I"
        elif typ in (1, 7): # byte / undefined
            fmt = f"<{count}B"
        elif typ == 2:      # ascii
            fmt = None
        else:
            fmt = None
        if fmt:
            vals = struct.unpack_from(fmt, buf, data_off)
            tags[tag] = vals[0] if len(vals) == 1 else list(vals)
        elif typ == 2:
            tags[tag] = buf[data_off:data_off + count].rstrip(b"\x00").decode("ascii", "replace")
    next_off = struct.unpack_from("<I", buf, base + n * 12)[0]
    return tags, next_off


def _all_ifds(buf: bytes) -> list[dict]:
    """Primary-chain IFDs, plus SubIFDs referenced by the primary one. Dedup by data offset."""
    if buf[:4] != b"II*\x00":
        raise ValueError("Not a little-endian classic TIFF")
    seen: set[int] = set()
    out: list[dict] = []

    def _walk(off: int) -> None:
        while off and off not in seen:
            seen.add(off)
            ifd, nxt = _read_ifd(buf, off)
            out.append(ifd)
            off = nxt

    # Primary chain
    first = struct.unpack_from("<I", buf, 4)[0]
    _walk(first)
    # SubIFDs referenced by the primary IFD (where GDAL puts COG overviews).
    if out and TAG_SUB_IFDS in out[0]:
        subs = out[0][TAG_SUB_IFDS]
        if isinstance(subs, int):
            subs = [subs]
        for s in subs:
            _walk(s)
    return out


def _decode_tile(raw: bytes, compression: int, predictor: int,
                 width: int, height: int) -> bytes:
    """Return raw pixel bytes for a single TIFF tile (uint8 single-band)."""
    if compression == 1:
        data = raw
    elif compression == 8:  # Deflate
        data = zlib.decompress(raw)
    else:
        raise ValueError(f"Unsupported TIFF compression {compression}")

    if predictor == 2:
        # Horizontal differencing: within each row, each byte adds its left neighbour.
        out = bytearray(data)
        stride = width  # 1 sample per pixel
        for row in range(height):
            base = row * stride
            prev = out[base]
            for i in range(1, stride):
                prev = (prev + out[base + i]) & 0xFF
                out[base + i] = prev
        data = bytes(out)
    elif predictor not in (1, 0, None):
        raise ValueError(f"Unsupported predictor {predictor}")
    return data


def _ifd_info(buf: bytes, ifd: dict) -> dict | None:
    """Pull the shape, tile layout, compression and georef out of an IFD, or None
    if the IFD is not a tiled uint8 raster."""
    need = (TAG_WIDTH, TAG_HEIGHT, TAG_TILE_W, TAG_TILE_H,
            TAG_TILE_OFF, TAG_TILE_BYTES)
    if not all(t in ifd for t in need):
        return None
    bits = ifd.get(TAG_BITS, 8)
    if isinstance(bits, list):
        bits = bits[0] if bits else 8
    if bits != 8:
        return None
    samples = ifd.get(TAG_SAMPLES, 1)
    if samples != 1:
        return None
    return {
        "width": ifd[TAG_WIDTH],
        "height": ifd[TAG_HEIGHT],
        "tile_w": ifd[TAG_TILE_W],
        "tile_h": ifd[TAG_TILE_H],
        "tile_offsets": (ifd[TAG_TILE_OFF] if isinstance(ifd[TAG_TILE_OFF], list)
                          else [ifd[TAG_TILE_OFF]]),
        "tile_bytes": (ifd[TAG_TILE_BYTES] if isinstance(ifd[TAG_TILE_BYTES], list)
                        else [ifd[TAG_TILE_BYTES]]),
        "compression": ifd.get(TAG_COMPRESS, 1),
        "predictor": ifd.get(TAG_PREDICTOR, 1),
    }


def read_cog_overview(path: Path) -> dict:
    """Return the smallest overview's full pixel grid plus its WGS84 extent.

    Shape returned:
        { west, east, south, north,
          width, height, pixel_lon, pixel_lat,
          pixels (bytes, row-major, len = width*height) }
    """
    buf = Path(path).read_bytes()
    ifds = _all_ifds(buf)
    if not ifds:
        raise ValueError(f"{path}: no IFDs")

    # Georef lives on the primary IFD; overviews share the same footprint.
    primary = ifds[0]
    scale = primary.get(TAG_PIXELSCALE) or []
    tie = primary.get(TAG_TIEPOINT) or []
    if not scale or not tie:
        raise ValueError(f"{path}: no georef tags")
    px_lon = float(scale[0])
    px_lat = float(scale[1])
    # ModelTiepoint: (I, J, K, X, Y, Z). For COGs the image anchor is at raster
    # (0,0), mapped to (west, north) in WGS84 degrees.
    west = float(tie[3])
    north = float(tie[4])

    # Pick the smallest raster (fewest pixels) — that's the /32 overview.
    best = None
    for ifd in ifds:
        info = _ifd_info(buf, ifd)
        if info is None:
            continue
        pixels_count = info["width"] * info["height"]
        if best is None or pixels_count < best[0]:
            best = (pixels_count, info)
    if best is None:
        raise ValueError(f"{path}: no readable tiled raster")
    info = best[1]
    W, H = info["width"], info["height"]
    TW, TH = info["tile_w"], info["tile_h"]
    cols_t = (W + TW - 1) // TW
    rows_t = (H + TH - 1) // TH
    expected = cols_t * rows_t
    if len(info["tile_offsets"]) != expected:
        raise ValueError(f"{path}: tile-count mismatch {len(info['tile_offsets'])} vs {expected}")

    # Overview pixel size = primary pixel size × (primary width / overview width).
    primary_info = _ifd_info(buf, primary) or {"width": W}
    factor = primary_info["width"] / W if W else 1.0
    ov_px_lon = px_lon * factor
    ov_px_lat = px_lat * factor

    out = bytearray(W * H)
    for ty in range(rows_t):
        for tx in range(cols_t):
            idx = ty * cols_t + tx
            off = info["tile_offsets"][idx]
            n = info["tile_bytes"][idx]
            tile_pixels = _decode_tile(
                buf[off:off + n], info["compression"], info["predictor"],
                TW, TH,
            )
            # Copy tile pixels into the overview, cropping on the right / bottom edges.
            for row in range(TH):
                dy = ty * TH + row
                if dy >= H:
                    break
                src_off = row * TW
                dst_off = dy * W + tx * TW
                copy_w = min(TW, W - tx * TW)
                out[dst_off:dst_off + copy_w] = tile_pixels[src_off:src_off + copy_w]

    east = west + W * ov_px_lon
    south = north - H * ov_px_lat
    return {
        "west": west, "east": east,
        "south": south, "north": north,
        "width": W, "height": H,
        "pixel_lon": ov_px_lon, "pixel_lat": ov_px_lat,
        "pixels": bytes(out),
    }


def sample(overview: dict, lon: float, lat: float) -> int | None:
    """Return the WorldCover class at (lon, lat), or None if outside the overview."""
    if lon < overview["west"] or lon >= overview["east"]:
        return None
    if lat <= overview["south"] or lat > overview["north"]:
        return None
    col = int((lon - overview["west"]) / overview["pixel_lon"])
    row = int((overview["north"] - lat) / overview["pixel_lat"])
    if col < 0 or col >= overview["width"] or row < 0 or row >= overview["height"]:
        return None
    return overview["pixels"][row * overview["width"] + col]
