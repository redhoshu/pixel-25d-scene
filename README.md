# pixel-25d-scene · 像素立体场景搭建

一个 Agent Skill：用「3D 白盒 + 正交相机 + 像素 1:1 贴回」搭建 2.5D 立体像素场景。

屏幕上像素规整不拉伸，底下却是真 3D——桥面走人、桥底钻人、多层台地、瀑布熔岩这类纯 2D 做不到的效果由此成立。适配 Godot / Cocos Creator / three.js / 抖音小游戏。

![同视角白盒底图](docs/preview.png)

上图是 `assets/example_layout.json` 导出的白盒底图（480×337 px），美术照它作画，碰撞体与它同一次导出。

## 它解决什么

把像素贴图直接贴到 3D 模型上，最常见的两个坑是**透视把像素拉歪**和**像素大小不统一**。这套方案的答案是：

- 正交相机，偏航恒为 0，俯角 θ 在 20°–65° 间取
- 几何先补偿、投影再压回：\(k_y = 1/\cos\theta\)，\(k_z = 1/\sin\theta\)
- 补偿之后屏幕坐标退化为 `u = x`、`v = y + z`，方块侧立面正好 h 像素、顶面正好 d 像素、横向正好 w 像素
- 白盒底图与碰撞体从同一份 layout 导出，地形和碰撞天生对齐
- 区域只标语义（`water` / `ice` / `lava`），改一个属性，材质、摩擦、光照三层同时联动

## 安装

作为 Skill 用，把仓库放进你的 skills 目录即可（仓库根目录就是技能目录）：

```bash
# Claude / Codex 等遵循 Agent Skills 约定的客户端
git clone https://github.com/redhoshu/pixel-25d-scene.git ~/.codex/skills/pixel-25d-scene

# 或直接复制到已有 skills 目录
cp -r pixel-25d-scene <your-skills-dir>/
```

豆包 / 支持 skills CLI 的客户端可走：

```bash
npx skills add redhoshu/pixel-25d-scene
```

## 直接跑一遍

只用 Python 标准库，无第三方依赖：

```bash
python3 scripts/gen_scene.py assets/example_layout.json -o out
```

输出：

- `out/whitebox.png` — 同视角白盒底图，480×337 px，整像素带网格
- `out/collision.json` — 11 个实心体 AABB、7 个阻挡物件、2 个出入口

美术只在白盒图上作画；位置不对就改 `assets/example_layout.json` 重导，**不要挪贴图**。

## 目录

```
SKILL.md                        四条不变量 / 核心推导 / 7 步工作流 / 验收清单
scripts/gen_scene.py            layout JSON -> 白盒 PNG + 碰撞体 JSON
assets/example_layout.json      可直接跑的示例：台地 + 6 级台阶 + 双瀑布 + 桥 + 亭
references/layout-schema.md     坐标系、字段语义、四种常见错误
references/engine-camera.md     Godot 4 / Cocos 3.8 / three.js / 抖音小游戏 配置
references/attribute-system.md  属性驱动的三层联动
```

## 边界

适合手工搭的叙事场景、城镇、庭院、馆所这类「美术精细 + 要真立体」的单图；不适合可自由挖土、无尽地形的体素沙盒——这是固定布局框架，代价是场景必须先设计。

## 许可

MIT
