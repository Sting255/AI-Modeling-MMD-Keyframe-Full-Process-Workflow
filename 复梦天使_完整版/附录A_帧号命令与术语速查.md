# 附录 A：帧号、命令与术语速查

## A1. 帧号/时间转换

| 对象 | 最小/最大 | 换算 |
|---|---|---|
| 原片/观测/部分诊断 JSON | 0–11,445 | `t 秒 = 原片帧 / 60` |
| Blender/成片/网格 CSV | 1–11,446 | `Blender 帧 = 原片帧 + 1` |
| 原始帧率/总时长 | 60 fps | `11446 / 60 = 190.7667 s = 3:10.77` |
| 原片黑尾 | 原片 11,444、11,445 /成片 11,445、11,446 | 求解全曲时延续到之前姿态，不作为有效测量 |
| 图像抽帧 `ffmpeg -ss` | 秒 = `(成片1起帧-1)/60` | 注意 `-ss 0` 是首帧，成片第 9781 帧约 163.0 s |
| 1:53 站位 | 约原片6780、成片6781 / 109–113s区间 | 重点防侧机位拆分前后排 |
| 2:43 背景重点 | 约163s/成片9781帧附近 | `spatial_review` 以 1 起报告 |
| 第8761帧双掌 | 原片8760附近 | 新版本 14 对指尖三角面，近景抽过 |
| 背光/背景亮峰 | 10,541、9,784 附近等 | 查是否发梢/尾巴扫过，不是假设都故障 |
| 竖屏段 | 成片8,073–11,115（3,043帧） | 音频起点 `(8073-1)/60=134.533333s` |

更多具体报告帧号需区分原片 0 起或网格/成片 1 起。写问题时同时写秒、成片帧、数据文件，少歧义。

## A2. 常用环境设定

```powershell
Set-Location D:\MMD
$env:PYTHONUTF8 = '1'
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$py = '.\.renderenv\Scripts\python.exe'
$bt = '.\制作工具\blender-5.2.3-windows-x64\blender.exe'
$ff = 'ffmpeg'
```

## A3. 最小只读检查

```powershell
# 文件规格，本地没有 ffprobe 时
ffmpeg -hide_banner -i '服务器渲染\angel_cuff_final_1217_1607\交付\01_复梦天使_MMD最终版.mp4'

# 完整解码（依赖的投影/图全片解码，会花几秒到几十秒）
ffmpeg -nostdin -v error -xerror -i '服务器渲染\angel_cuff_final_1217_1607\交付\01_复梦天使_MMD最终版.mp4' -f null -

# 计算文件哈希
Get-FileHash '服务器渲染\angel_cuff_final_1217_1607\交付\01_复梦天使_MMD最终版.mp4' -Algorithm SHA256

# 仅看动作指标（基本不涉及重渲染）
& $py -B 制作工具\native_metrics.py --full --work-dir '制作\原生60帧\全曲'
```

注意 `native_metrics --work-dir` 会在给定目录写 `骨骼验收.json`。若只是不能破坏旧报告，先复制项目/报告或换新目录。

## A4. 动作/烘焙/服务器/后期命令索引

```powershell
# 动作求解（先备份旧 motion.npz；脚本内固定输出）
& $py -B 制作工具\native_motion.py --full

# 目标工程（stage.blend）
& $bt -b --python-exit-code 1 -P 制作工具\native_stage.py -- --full

# 烘焙次级物理
& $bt -b --python-exit-code 1 -P 制作工具\native_physics.py

# 导出服务器副本
& $bt -b '制作\原生60帧\空间运镜版\空间运镜.blend' --python-exit-code 1 `
  -P 制作工具\server_bundle.py -- '新目录\export'

# 竖屏投影
& $py -B 制作工具\portrait_camera.py '新目录\portrait.npz'

# 正式合三版（要求 job\渲染 与 manifest）
& $py -B 制作工具\final_mux.py --work-dir (Resolve-Path '服务器渲染\<job>').Path `
  --manifest '服务器渲染\<job>\manifest.txt'

# 背景复核
$env:PYTHONPATH = '制作工具'
& $py -B -c "from pathlib import Path; from spatial_review import review; f=Path('服务器渲染/<job>/交付'); review(next(f.glob('01_*.mp4')), f/'亮度.csv', 1)"

# 竖屏拼接封装（路径写死，复用先改 make_vertical_delivery.py）
& $py -B 制作工具\make_vertical_delivery.py
```

服务器检查/提交命令模板、哈希循环在 08 篇；直接复制时替换 `<job>`、`<first>`、`<last>` 等占位，不要执行带占位符的脚本。

## A5. 关键术语

| 术语 | 含义 |
|---|---|
| 原生60帧 | 以源60帧逐帧求解/记录骨骼，不是把30帧动画插值 |
| `observations60.npz` | 多模型筛选后的一致二维观测与来源掩码；NaN=缺失 |
| `motion.npz` | 连续60fps三人骨骼/根/相机数据；不等同最终蒙皮 |
| `stage.blend` | 动作写入目标骨架后的场景；未烘焙物理层 |
| `physics.blend` | 叠加离线头发/衣摆/饰物物理后的工程 |
| `native_cloth.py` | 渲染时在蒙皮网格上修正的层，普通视口看不到 |
| `audit CSV` | 渲染时每帧三角角色几何指标，每行一角色 |
| `cuff` / 袖口 | 腕部袖片与手、前臂、另一袖的接触区域 |
| `hem` / 裙摆 | 裙片中下缘；自交、内层、腿部数分开统计 |
| `cel` / 卡通着色 | 把漫反射/高光分段量化的非写实渲染；本项目按材质分支 |
| `trim curtain` | 将幕布顶点z钳≥0，修地板下延导致的图案/反射暗带 |
| `portrait` | 由原生3D重新投影的9:16镜头，不是横屏中心裁 |
| `PIP` | 右下角小窗，固定位置/尺寸、覆盖约16% |
| `faststart` | MP4 moov原子移至前部以便网络边下边放 |
| `素材二次配布` | 把镜头/角色等源数据再提供给第三方；需另看许可，不等同于发布成片 |

## A6. 历史阶段和当前版别速认

- `原生60帧/全曲`：60fps固定机位和物理基线，最全的原始记录。
- `原生60帧/运镜版`、`原生60帧/最终交付`：前一阶段本机最终工程与交付（含旧28段/HJT/face/职业视线评审），不等于最终服务器第三轮。
- `服务器渲染/angel_final_20261217_140144`：第一轮服务器空间运镜版，47分14秒；旧暗带/抗闪后修，不作为最终。
- `angel_soft1217` → `angel_drape1217` → `angel_cuff1217`：三轮480帧物理试算，顺序是胸肩→腰前共享位移→左袖重配。
- `angel_cuff_final_1217_1607`：最终第三轮主片三版。
- `angel_vertical_final1217`：竖屏3,043帧成片；`angel_vertical1217` 是其前置试验预演目录。
