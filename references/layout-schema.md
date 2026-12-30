# 布局数据结构

一份 layout JSON 同时喂给白盒渲染和碰撞导出，改布局就同时改两边。

## 顶层

```json
{
  "meta": { "name": "canyon", "pitch_deg": 61.3, "unit": "px", "tile": 16 },
  "surfaces": { "grass": { "material": "opaque", "friction": 1.0, "light": null } },
  "boxes": [],
  "props": [],
  "entrances": []
}
```

| 字段 | 含义 | 约束 |
|---|---|---|
| `meta.pitch_deg` | 俯角 θ | 20–65，超出脚本直接报错 |
| `meta.unit` | 单位 | 恒为 `px`，不要改成米 |
| `meta.tile` | 最小贴图单元 | 16 或 32，白盒网格按此画 |
| `meta.name` | 场景名 | 只用于输出，不影响坐标 |

## 坐标系

- `x` 向右，`z` 向屏幕上方（越大越远），`y` 向上（高度）
- 全部整数像素；`y` 是**底面高度**，`h` 是高度，方块占据 `[y, y+h]`
- 屏幕投影：`u = x`，`v = y + z`，脚本和引擎必须一致

## boxes（地形，参与碰撞）

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 唯一，碰撞体名字 |
| `x` `z` `w` `d` | 是 | 足迹矩形，像素 |
| `y` `h` | 是 | 底面高度与高度 |
| `surface` | 是 | 语义标签，见 `surfaces` |
| `solid` | 否 | 默认 true；false 表示纯视觉 |
| `patch` | 否 | 默认 false；刻意嵌在别的体块里的贴片（水面、地砖）设 true，跳过重叠告警 |

## props（可拆装物件：树、亭、桥墩、瀑布）

字段同 boxes，另有 `kind`（tree / building / pillar / fx）。默认 `blocking: true` 写入碰撞；`blocking: false` 的（如瀑布特效）只画不挡。

拆装原则：树、亭、灯这类一律做成 props，不要烘进地面的大贴图里，否则改一个物件就要重画整张图。

## entrances（跨图出入口）

```json
{ "id": "to_village", "x": 464, "z": 140, "w": 16, "d": 32, "y": 16, "to": "village" }
```

`to` 指向目标场景 id；`y` 是落脚面高度，必须等于相邻可站立面。白盒上出入口画成洋红方框，方便对齐。

## surfaces（属性表）

只写语义，具体联动由 `references/attribute-system.md` 的驱动层决定：`material` 决定视觉表现，`friction` 决定物理，`light` 决定 3D 光照。

## 常见错误

- 两套坐标：layout 用像素，引擎里又乘了一次比例 → 全部走样
- 把地形画进贴图再补碰撞 → 白盒和碰撞立刻不同源
- 实心体互相嵌套却不加 `patch` → 脚本告警说明碰撞会互相挤占
- 楼梯阶差不是整数像素 → 屏幕上台阶忽高忽低
