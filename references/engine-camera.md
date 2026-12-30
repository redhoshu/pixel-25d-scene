# 引擎相机与采样配置

三种引擎的配置不同，但四个参数必须一致：**正交投影、偏航 0、俯角 θ、正交高度 = 视口高 / PPU**。

## 通用换算

```text
ortho_height = 视口高度(px) / PPU     # PPU = 1 texel 对应多少屏幕像素
几何缩放     = Vector3(1, 1/cos θ, 1/sin θ)
相机旋转     = (-θ, 0, 0)   # 先俯后无偏航
```

把 `1/cosθ`、`1/sinθ` **烘进网格顶点**，而不是给 Transform 设非等比缩放——非等比缩放会让法线走样，光照发灰。

## Godot 4

```gdscript
var cam := Camera3D.new()
cam.projection = Camera3D.PROJECTION_ORTHOGONAL
cam.size = viewport_h / ppu
cam.rotation_degrees = Vector3(-pitch_deg, 0, 0)
cam.position = Vector3(0, dist * sin(deg2rad(pitch_deg)), -dist * cos(deg2rad(pitch_deg)))
cam.keep_aspect = Camera3D.KEEP_HEIGHT
```

- 材质：`StandardMaterial3D` 或 `ORMMaterial3D`，`texture_filter = BaseMaterial3D.TEXTURE_FILTER_NEAREST`
- 关掉阴影/SSAO 以外的柔化，像素场景不需要软阴影；要立体感用烘焙 AO 贴图
- 2D 叠层（UI、特效）用 `CanvasItem.texture_filter = TEXTURE_FILTER_NEAREST`

## Cocos Creator 3.8

- Camera 组件：`ProjectionType.ORTHO`，`orthoHeight = viewport_h / ppu / 2`（Cocos 里是半高）
- 贴图：`texture.setFilters(Texture2D.Filter.NEAREST, Texture2D.Filter.NEAREST)`，`setMipFilter(Texture2D.Filter.NONE)`
- 材质用 `builtin-unlit` 起步，避免 PBR 把像素色压暗；需要受光再换 `builtin-standard` 并关掉粗糙度贴图

## three.js / WebGL2

```js
const cam = new THREE.OrthographicCamera(-W/2, W/2, H/2, -H/2, 0.1, 2000);
cam.position.set(0, dist*Math.sin(theta), -dist*Math.cos(theta));
cam.lookAt(0, 0, 0);
group.scale.set(1, 1/Math.cos(theta), 1/Math.sin(theta));  // 或烘进几何
tex.magFilter = THREE.NearestFilter;
tex.minFilter = THREE.NearestFilter;
tex.generateMipmaps = false;
```

## 抖音小游戏

- 走 WebGL2，若降级到 WebGL1 需要 `OES_element_index_uint`
- 纹理必须 `LINEAR→NEAREST`，并关闭 mipmap（小游戏默认会开，肉眼可见糊）
- canvas 尺寸按设备像素比取整，DPR 非整数时容易出半像素采样，建议锁 DPR=2 或手动取整

## 整像素纪律

- 相机位置只允许按整像素步进：`pos = round(pos * ppu) / ppu`
- 禁止运行时缩放相机（改 `ortho_height`）；要缩放只能整体换 PPU 档位
- 像素图的 UV 起止点必须落在整数 texel 上，否则会出现 1px 的接缝

## 自检

1. 贴一张 4×4 texel 棋盘的测试材质到地面，屏幕上每格必须是 4×4 像素，斜边无锯齿、无摩尔纹
2. 相机缓慢平移，观察纹理是否爬行；爬行说明存在亚像素位移
3. 在屏幕四角各放一个 1×1 texel 的标记，缩放窗口后仍应是 1×1（正交高度跟随视口高）
