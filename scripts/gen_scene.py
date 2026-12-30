#!/usr/bin/env python3
"""SaP 风格 2.5D 场景导出器。

layout JSON -> 同视角白盒底图 PNG + 碰撞体 JSON，一次导出、同源对齐。

投影约定（俯角 theta，偏航 0，几何已按 ky/kz 补偿）：
    u = x,  v = y + z
即侧立面正好 h 像素高、顶面正好 d 像素深、横向正好 w 像素宽，全部整数像素。

用法:
    python3 gen_scene.py layout.json -o out/
"""
import argparse
import json
import math
import os
import struct
import zlib

DEFAULT_SURFACE = {"material": "opaque", "friction": 1.0, "light": None}


# ---------------------------------------------------------------- PNG 输出
def write_png(path, w, h, pix):
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += pix[y * w * 3:(y + 1) * w * 3]

    def chunk(typ, data):
        return (struct.pack(">I", len(data)) + typ + data
                + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    blob = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(blob)


def fill_rect(pix, W, H, x1, y1, x2, y2, color):
    x1 = max(0, min(W, int(x1)))
    x2 = max(0, min(W, int(x2)))
    y1 = max(0, min(H, int(y1)))
    y2 = max(0, min(H, int(y2)))
    if x2 <= x1 or y2 <= y1:
        return
    row = bytes(color) * (x2 - x1)
    for y in range(y1, y2):
        off = (y * W + x1) * 3
        pix[off:off + len(row)] = row


def stroke_rect(pix, W, H, x1, y1, x2, y2, color, t=1):
    fill_rect(pix, W, H, x1, y1, x2, y1 + t, color)
    fill_rect(pix, W, H, x1, y2 - t, x2, y2, color)
    fill_rect(pix, W, H, x1, y1, x1 + t, y2, color)
    fill_rect(pix, W, H, x2 - t, y1, x2, y2, color)


# ---------------------------------------------------------------- 数据校验
def load_layout(path):
    with open(path, "r", encoding="utf-8") as f:
        layout = json.load(f)
    meta = layout.setdefault("meta", {})
    meta.setdefault("pitch_deg", 61.3)
    meta.setdefault("tile", 16)
    meta.setdefault("unit", "px")
    if not 20.0 <= float(meta["pitch_deg"]) <= 65.0:
        raise ValueError("pitch_deg 必须在 20~65 之间，否则像素比例补偿失真")
    layout.setdefault("surfaces", {})
    layout.setdefault("boxes", [])
    layout.setdefault("props", [])
    layout.setdefault("entrances", [])
    items = layout["boxes"] + layout["props"]
    if not items:
        raise ValueError("layout 里没有任何 boxes / props")
    for it in items:
        for key in ("x", "z", "y", "w", "d", "h"):
            it.setdefault(key, 0)
        if it["w"] <= 0 or it["d"] <= 0 or it["h"] < 0:
            raise ValueError("尺寸非法: %s" % it.get("id", it))
        it.setdefault("id", "item_%d" % id(it))
        it.setdefault("surface", "solid")
        it.setdefault("patch", False)
    for b in layout["boxes"]:
        b.setdefault("solid", True)
    for p in layout["props"]:
        p.setdefault("blocking", True)
        p["_is_prop"] = True
    return layout


def surface_props(layout, name):
    surf = dict(DEFAULT_SURFACE)
    surf.update(layout["surfaces"].get(name, {}))
    return surf


def check_overlap(layout):
    warns = []
    solids = [b for b in layout["boxes"] if b.get("solid") and not b.get("patch")]
    for i in range(len(solids)):
        a = solids[i]
        for b in solids[i + 1:]:
            ox = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
            oz = min(a["z"] + a["d"], b["z"] + b["d"]) - max(a["z"], b["z"])
            oy = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
            if ox > 0 and oz > 0 and oy > 0:
                warns.append("实心体体积重叠: %s <-> %s (%dx%dx%d)，"
                             "如属刻意嵌套请给其中一个加 \"patch\": true"
                             % (a["id"], b["id"], ox, oy, oz))
    return warns


# ---------------------------------------------------------------- 渲染
def render(layout, out_png, tint=False, grid=True):
    theta = math.radians(float(layout["meta"]["pitch_deg"]))
    tile = int(layout["meta"]["tile"])
    items = layout["boxes"] + layout["props"]
    ents = layout["entrances"]

    xs = [it["x"] for it in items] + [it["x"] + it["w"] for it in items]
    vs = [it["y"] + it["z"] for it in items] + \
         [it["y"] + it["h"] + it["z"] + it["d"] for it in items]
    vmin = min(vs)
    umin, umax = min(xs), max(xs)
    vmax = max(vs)
    W = int(umax - umin)
    H = int(vmax - vmin) + 1

    pix = bytearray([255] * (W * H * 3))

    tint_col = {
        "water": ((214, 232, 245), (196, 220, 238)),
        "ice": ((224, 244, 252), (206, 230, 244)),
        "lava": ((246, 226, 218), (238, 206, 194)),
        "void": ((248, 248, 248), (232, 232, 232)),
    }

    # 逐像素深度缓冲。斜俯视下沿相机前向的深度（补偿空间）：
    #   depth = z*cos(theta) - y*sin(theta)，越小越靠近相机（取最小值）。
    tan_t = math.tan(theta)
    zbuf = [1e18] * (W * H)
    edge_c = (120, 120, 120)

    for it in items:
        x1 = int(round(it["x"] - umin))
        x2 = int(round(it["x"] + it["w"] - umin))
        v_split = it["y"] + it["h"] + it["z"]
        sy1 = int(round(vmax - (v_split + it["d"])))
        sy_split = int(round(vmax - v_split))
        sy2 = int(round(vmax - (it["y"] + it["z"])))

        top_c, front_c = (240, 240, 240), (196, 196, 196)
        if it.get("_is_prop"):
            top_c, front_c = (244, 236, 226), (226, 210, 194)
        if tint and it["surface"] in tint_col:
            top_c, front_c = tint_col[it["surface"]]

        y1 = it["y"] + it["h"]
        z0 = it["z"]
        for sy in range(max(0, sy1), min(H, sy2)):
            v = vmax - sy
            if sy < sy_split:                       # 顶面：y 固定为 y1
                z = min(max(v - y1, z0), z0 + it["d"])
                depth = -tan_t * y1 + z / tan_t
                col = top_c
            else:                                   # 近侧立面：z 固定为 z0
                y = min(max(v - z0, it["y"]), y1)
                depth = -tan_t * y + z0 / tan_t
                col = front_c
            edge_row = (sy == sy1 or sy == sy2 - 1)
            row_off = sy * W
            for x in range(max(0, x1), min(W, x2)):
                idx = row_off + x
                if depth >= zbuf[idx]:
                    continue
                zbuf[idx] = depth
                c = edge_c if (edge_row or x == x1 or x == x2 - 1) else col
                o = idx * 3
                pix[o] = c[0]
                pix[o + 1] = c[1]
                pix[o + 2] = c[2]

    def blend_dark(x, y):
        if not (0 <= x < W and 0 <= y < H):
            return
        o = (y * W + x) * 3
        for k in range(3):
            pix[o + k] = (pix[o + k] * 3 + 48) // 4

    if grid:
        for gx in range(0, W, tile):
            for y in range(H):
                blend_dark(gx, y)
        vline = math.ceil(vmin / tile) * tile
        while vline <= vmax:
            yy = int(round(vmax - vline))
            if 0 <= yy < H:
                for x in range(W):
                    blend_dark(x, yy)
            vline += tile

    for e in ents:
        x1 = int(round(e["x"] - umin))
        x2 = int(round(x1 + e.get("w", tile)))
        ey = e.get("y", 0)
        sy1 = int(round(vmax - (ey + e.get("z", 0) + e.get("d", tile))))
        sy2 = int(round(vmax - (ey + e.get("z", 0))))
        stroke_rect(pix, W, H, x1, sy1, x2, sy2, (214, 84, 168), 2)

    write_png(out_png, W, H, pix)
    return W, H


# ---------------------------------------------------------------- 导出碰撞
def export_collision(layout, out_json):
    theta = math.radians(float(layout["meta"]["pitch_deg"]))
    k_y, k_z = 1.0 / math.cos(theta), 1.0 / math.sin(theta)
    solids, props, ents = [], [], []
    for b in layout["boxes"]:
        if not b.get("solid"):
            continue
        s = surface_props(layout, b["surface"])
        solids.append({
            "id": b["id"], "surface": b["surface"],
            "min": [b["x"], b["y"], b["z"]],
            "max": [b["x"] + b["w"], b["y"] + b["h"], b["z"] + b["d"]],
            "material": s.get("material"), "friction": s.get("friction"),
            "light": s.get("light"),
        })
    for p in layout["props"]:
        if not p.get("blocking"):
            continue
        props.append({
            "id": p["id"], "kind": p.get("kind", "prop"),
            "min": [p["x"], p["y"], p["z"]],
            "max": [p["x"] + p["w"], p["y"] + p["h"], p["z"] + p["d"]],
        })
    for e in layout["entrances"]:
        ents.append({
            "id": e.get("id", "entrance"), "to": e.get("to"),
            "center": [e["x"] + e.get("w", 16) / 2.0,
                       e.get("y", 0), e.get("z", 0) + e.get("d", 16) / 2.0],
            "size": [e.get("w", 16), e.get("d", 16)],
        })

    data = {
        "meta": {
            "name": layout["meta"].get("name", "scene"),
            "pitch_deg": layout["meta"]["pitch_deg"],
            "unit": layout["meta"]["unit"],
            "tile": layout["meta"]["tile"],
            "scale_y": round(k_y, 4), "scale_z": round(k_z, 4),
        },
        "solids": solids, "props": props, "entrances": ents,
    }
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return data


def main():
    ap = argparse.ArgumentParser(description="2.5D 像素场景导出：layout -> 白盒 PNG + 碰撞体")
    ap.add_argument("layout")
    ap.add_argument("-o", "--out", default="out")
    ap.add_argument("--no-grid", action="store_true")
    ap.add_argument("--tint", action="store_true", help="按 surface 给白盒浅色着色")
    args = ap.parse_args()

    layout = load_layout(args.layout)
    os.makedirs(args.out, exist_ok=True)
    name = layout["meta"].get("name", "scene")
    png_path = os.path.join(args.out, "whitebox.png")
    col_path = os.path.join(args.out, "collision.json")

    warns = check_overlap(layout)
    W, H = render(layout, png_path, tint=args.tint, grid=not args.no_grid)
    data = export_collision(layout, col_path)

    area = 0
    for it in layout["boxes"]:
        area += it["w"] * it["d"]
    print("场景: %s  俯角 %.1f°  单位 %s" % (name, float(layout["meta"]["pitch_deg"]),
                                        layout["meta"]["unit"]))
    print("白盒: %s  %dx%d px" % (png_path, W, H))
    print("碰撞: %s  实心 %d / 阻挡物件 %d / 出入口 %d"
          % (col_path, len(data["solids"]), len(data["props"]), len(data["entrances"])))
    print("地面像素: %d  texel 预算(16x16 单元): %d" % (area, area // 256))
    if W * H > 4096 * 4096:
        print("警告: 白盒超出 4096^2，多数引擎贴图上限会截断，请分图")
    for w in warns:
        print("警告: " + w)
    print("提示: 美术只在 whitebox.png 上作画；错位改 layout 重导，不要挪贴图。")


if __name__ == "__main__":
    main()
