from __future__ import annotations

import csv
import hashlib
from pathlib import Path


INDEX = Path(__file__).resolve().parent
ROOT = INDEX.parent
WORKFLOW = ROOT.parent

CATEGORY_META = {
    "01_采集与源观测": ("G0 多源观测", "02_原片多源动捕与观测数据.md;12_工具软件程序全清单.md;13_脚本入口参数与产物.md"),
    "02_动作重定向": ("G1 60帧动作", "03_60帧骨骼重定向与动作验收.md;12_工具软件程序全清单.md;13_脚本入口参数与产物.md"),
    "03_物理布料与衣物": ("G2/G6 物理布料", "04_布料物理与三轮增强.md;12_工具软件程序全清单.md;13_脚本入口参数与产物.md"),
    "04_镜头表情与渲染": ("G3/G8 镜头表情渲染", "05_面部表情口型与表演层.md;06_镜头设计与镜头数据.md;07_卡通渲染着色与背景抗闪.md;13_脚本入口参数与产物.md"),
    "05_合成验收与竖屏": ("G7/G9 后期竖屏", "09_后期合成与成片验收.md;10_竖屏短视频制作.md;13_脚本入口参数与产物.md"),
    "06_历史试验与诊断": ("H 历史诊断", "11_问题排查与质量基线.md;13_脚本入口参数与产物.md"),
}

ROLE_STATUS = {
    "apply_vmd.py": ("历史 VMD 应用/转换辅助，不是当前镜头入口", "历史"),
    "beat.py": ("音乐节拍/重音检测，为动作与镜头切点提供节拍", "数据链"),
    "beat2.py": ("节拍检测第二版试验", "历史/试验"),
    "beat3.py": ("节拍检测第三版试验", "历史/试验"),
    "bench_detect.py": ("采集/检测性能基准", "诊断"),
    "capture_dense3d.py": ("FlowHMR/SAM3D 分段局部三维候选采集", "数据链"),
    "capture_extra.py": ("RTMPose、RTMW 等二维观测补采", "数据链"),
    "capture_flow.py": ("原片与关节候选的稀疏双向光流采集", "数据链"),
    "capture_hands.py": ("手部局部观测补采", "数据链"),
    "capture_landmarks.py": ("MediaPipe Pose/Hand 局部采集；[--hands]", "数据链"),
    "capture_mhr.py": ("FlowHMR MHR70 局部三维/相机坐标采集", "数据链"),
    "capture_rtm.py": ("RTM/RTMW 人体关键点采集入口", "数据链"),
    "download_flowhmr.py": ("下载 FlowHMR 运行时与权重", "数据链"),
    "extract_flowhmr.py": ("从 FlowHMR 原始结果提取观测", "数据链"),
    "extract_pose.py": ("从 pose 目录提取二维姿态候选", "数据链"),
    "fetch_runtime.py": ("整理/下载采集运行时依赖", "数据链"),
    "native_capture.py": ("原片截帧与观测输入准备辅助", "数据链"),
    "prepare_motion_sources.py": ("多源分数/躯干/邻域投票融合，生成 observations60.npz", "正式数据链"),
    "arms_v12.py": ("第 12 版手臂求解/检查脚本", "历史"),
    "dance.py": ("最初版舞蹈动作求解/重定向试验", "历史"),
    "dance_body_v2.py": ("第二版身体动作求解", "历史"),
    "dance_solve.py": ("早期舞蹈动作求解", "历史"),
    "dance_track.py": ("早期原片跟踪/动作轨迹脚本", "历史"),
    "face_v11.py": ("第 11 版面部/表演曲线脚本", "历史"),
    "hands_v13.py": ("第 13 版手部求解脚本", "历史"),
    "joint_check_v9.py": ("第 9 版关节连续性/约束检查", "诊断"),
    "jump_check.py": ("起跳/离地数值检查辅助", "诊断"),
    "jump_review.py": ("起跳/翻转重点帧抽看与拼图", "诊断"),
    "limb_metrics.py": ("四肢关节/长度/连续性指标统计", "诊断"),
    "music_v10.py": ("第 10 版音乐节拍与段落对齐", "历史/数据链"),
    "native_hands.py": ("手型/遮挡视觉证据与手部方向模块，被 native_motion 导入", "正式模块"),
    "native_legs.py": ("承重脚、腾空、屈膝轨迹模块，被 native_motion 导入", "正式模块"),
    "native_metrics.py": ("骨骼验收 JSON；[--full] [--work-dir]", "正式验证"),
    "native_motion.py": ("全曲 60 fps 多人目标骨求解入口；无参试拍，--full 全曲", "正式主链"),
    "native_source.py": ("相机标定、尺度、源观测与重建几何模块", "正式模块"),
    "native_stage.py": ("从 motion.npz 生成 stage.blend（角色/曲线/相机）", "正式主链"),
    "performance.py": ("早期表演/表情驱动试验", "历史"),
    "performance_v2.py": ("第二版表演/表情驱动试验", "历史"),
    "steps_check.py": ("落脚、滑步与足部支撑检查", "诊断"),
    "watch_job.ps1": ("本地长任务日志/状态监控辅助", "辅助"),
    "check_secondary.py": ("布料/次级运动专项检查", "诊断"),
    "cloth_v10.py": ("布料校正继承链历史版本（发束/裙摆/尾饰等扩展）", "依赖/历史"),
    "cloth_v11.py": ("布料校正继承链：左右袖/手材质分组与腕部基础", "依赖/历史"),
    "cloth_v15.py": ("布料校正继承链：裙摆/袖口迭代", "依赖/历史"),
    "cloth_v16.py": ("布料校正继承链：SelfContact 等自碰撞中间版", "依赖/历史"),
    "cloth_v17.py": ("布料校正继承链：自碰撞/袖口/前臂/手/裙摆压叠，父类", "正式依赖"),
    "cloth_v3.py": ("最早布料几何校正基础版，继承根", "依赖/历史"),
    "cuff_check.py": ("袖口贴合/穿模局部检查", "诊断"),
    "cuff_fit.py": ("袖口局部拟合/修正试验", "试验"),
    "dance_check.py": ("动作/衣物联动检查辅助", "诊断"),
    "dance_physics.cpp": ("骨链弹簧阻尼/约束/碰撞 C++ 求解核心，MSVC /O2 编译", "正式依赖"),
    "dance_physics.py": ("骨链动力烘焙 Python 包装与写回；由 native_physics 调用", "正式主链"),
    "drape_review.py": ("第 2/3 轮试片对比、接缝残差、半速/袖口热点图", "试验验证"),
    "drape_trial.py": ("肩背衰减、共享前腰布层、16 点环向耦合、--refit-cuff 增强", "正式增强"),
    "native_cloth_check.py": ("逐帧网格审计 Probe；--merge/指定帧/--audit 使用", "正式验证"),
    "native_cloth.py": ("渲染期 Corrector 布料校正主类，被 concert 加载", "正式依赖"),
    "native_physics.py": ("Blender 物理烘焙入口；stage.blend -> physics.blend + physics.json", "正式主链"),
    "soft_compare.py": ("第一轮软体试片与旧交付同帧对照/预览", "试验验证"),
    "soft_trial.py": ("第一轮胸/骨盆惯性与基础修正子类，被 drape_trial 继承", "依赖/试验"),
    "build_base.py": ("早期工程/舞台基础构建脚本", "历史"),
    "build_stage_preview.py": ("旧舞台/机位预览构建脚本", "历史"),
    "compare_v5.py": ("第 5 版效果对比拼图/指标脚本", "历史"),
    "concert.py": ("正式渲染入口：Blender bpy + 自研 GL 着色、分段 MP4、审计 CSV", "正式主链"),
    "final_camera.py": ("旧 28 段镜头设计，保留作历史对照", "历史"),
    "final_face_audio.py": ("UVR-MDX-NET 人声分离，输出 voice.wav 供口型/表情", "正式主链"),
    "final_face.py": ("口型/眨眼/眉笑曲线烘焙到形态键与验证 JSON", "正式主链"),
    "final_flicker.py": ("旧固定/旧镜头背景局部闪扫描补偿，不用于空间新片", "历史"),
    "final_hjt_probe.py": ("HJT_Shaders 插件注册/节点评估脚本", "仅评估"),
    "final_look.py": ("正式材质/卡通着色 GAME、光效、稳定叠层与头部方向", "正式依赖"),
    "lookdev_test.py": ("外观开发单帧试样", "评估"),
    "lookdev.py": ("外观开发/材质灯光样张脚本", "评估"),
    "mcp_call.mjs": ("Blender MCP/自动操作外部调用辅助", "辅助"),
    "native_camera.py": ("旧原生 60 fps 固定机位与预览", "历史"),
    "native_finish.ps1": ("旧本机原生片尾/收尾启动脚本", "历史"),
    "portrait_camera.py": ("9:16 竖屏投影与眼点生成；写 portrait.npz", "正式主链"),
    "render_v8.py": ("第 8 版试片渲染包装", "历史"),
    "server_bundle.py": ("把工程打成独立 concert.blend + assets/ + materials.json", "正式主链"),
    "shots.py": ("早期分镜/机位测试", "历史"),
    "shots_test.py": ("旧分镜测试", "历史"),
    "shots_v10.py": ("第 10 版分镜/机位试验", "历史"),
    "shots_v8.py": ("第 8 版分镜/机位试验", "历史"),
    "spatial_camera.py": ("从参考 VMD 插值改编的 17 段空间运镜，生成 camera.npz/镜头表", "正式主链"),
    "spatial_review.py": ("运动补偿局部背景亮度三帧反弹检测", "正式验证"),
    "stage.py": ("旧舞台几何/灯光脚本", "历史"),
    "starlight.py": ("旧舞台光效/背景试验", "历史"),
    "toon_material_report.py": ("卡通材质/节点统计报告", "评估"),
    "check_masked.py": ("遮罩/遮挡范围检查", "诊断"),
    "check_mirror.py": ("镜像/反射检查辅助", "诊断"),
    "check_stage.py": ("舞台结构/对象检查", "诊断"),
    "check_vmd_bones.py": ("参考/目标 VMD 骨骼名与通道检查", "诊断"),
    "final_mux.py": ("三版成片合成、时间戳/音轨/全片检查；--work-dir --manifest", "正式主链"),
    "inspect_scene.py": ("工程/场景对象与资源检查辅助", "诊断"),
    "make_covers.py": ("封面/抽图辅助", "辅助"),
    "make_vertical_delivery.py": ("竖屏 8,073–11,115 渲染段合成、音轨与交付", "正式主链"),
    "native_delivery.py": ("旧本机原生渲染/合成交付包装，保留基线", "历史"),
    "native_review.py": ("视频时间戳/解码/缩略图/拼接 QC 库与辅助 CLI", "正式辅助"),
    "test_addons.py": ("Blender 插件加载与可用性测试", "诊断"),
    "verify_clean_stage.py": ("清洁舞台/无旧对象回归验证", "验证"),
    "verify_crossing_fix.py": ("人物交叉/穿模修正回归验证", "验证"),
    "verify_delivery_v10.py": ("第 10 版交付验证", "历史验证"),
    "verify_duplicate_fix.py": ("重复对象/重复骨修复验证", "验证"),
    "verify_memory_prune.py": ("内存/缓存清理逻辑验证", "验证"),
    "verify_reference.py": ("参考视频/帧对齐验证", "验证"),
    "verify_v3.py": ("第 3 版回归验证", "历史验证"),
    "mmd-render": ("旧通用服务器启动器本机副本；最终两任务以 07_服务器脚本快照为准", "历史/远程快照"),
    "sam2_crossing_inputs.py.orig": ("SAM2 交叉遮挡材料/脚本旧备份", "历史"),
    "temporal_check.py": ("时域连续性/抖动诊断", "诊断"),
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def make_script_map() -> None:
    rows = list(csv.DictReader((INDEX / "自制脚本清单.csv").open(encoding="utf-8-sig", newline="")))
    out_rows = []
    for row in rows:
        category = row["category"]
        original_name = row["file"]
        archive = Path(row["archive"])
        if not archive.is_absolute():
            archive = ROOT.parent / archive
        role, status = ROLE_STATUS.get(original_name, ("", ""))
        if not role:
            if original_name.startswith("dance_v"):
                role, status = (f"历史动作求解 {original_name}，保留作版本追溯", "历史")
            elif original_name.startswith("diag"):
                role, status = ("诊断/物理/画面迭代脚本（按编号保留）", "历史/诊断")
            elif original_name == "check.py" and "第三版" in row["source"]:
                role, status = ("第三版衣物检查目录的旧检查脚本", "历史/诊断")
            elif original_name == "check.py":
                role, status = ("第 10 版物理测试目录的旧检查脚本", "历史/诊断")
            elif original_name == "read.py":
                role, status = ("第三版衣物检查目录的读取/汇总辅助", "历史/诊断")
            elif original_name == "run.ps1":
                role, status = ("第三版衣物检查目录的旧运行脚本", "历史/诊断")
        if not role:
            role, status = ("阶段辅助脚本，详见 13_脚本入口参数与产物.md 与源码", "待核")
        stage, docs = CATEGORY_META[category]
        out_rows.append(
            {
                "category": category,
                "file": original_name,
                "stage": stage,
                "status": status,
                "role": role,
                "primary_docs": docs,
                "archive_relpath": archive.relative_to(ROOT).as_posix(),
                "source": row["source"],
                "bytes": row["bytes"],
                "sha256": row["sha256"],
            }
        )
    out = INDEX / "脚本与阶段对应表.csv"
    with out.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(out_rows[0].keys()))
        writer.writeheader()
        writer.writerows(out_rows)
    print(f"script map: {len(out_rows)} rows -> {out.name}")


def make_program_inventory() -> None:
    rows: list[dict[str, str]] = []

    def add(name: str, version: str, kind: str, platform: str, stage: str, status: str, docs: str, role: str, location: str) -> None:
        rows.append(
            {
                "name": name,
                "version": version,
                "kind": kind,
                "platform": platform,
                "stage": stage,
                "status": status,
                "primary_docs": docs,
                "role": role,
                "original_location": location,
                "packaged_with_workflow": "否（只记录名称与版本）",
            }
        )

    add("Windows + PowerShell", "Windows 11 专业工作站版", "操作系统/命令行", "本机", "全流程", "使用", "01_制作历程与总架构.md;12_工具软件程序全清单.md", "启动脚本、运行 Python/Blender、拼图、哈希、文件管理", "本机系统")
    add("OpenSSH ssh / scp", "Windows 内置客户端，主机别名 YOUR_SSH_HOST", "网络/传输工具", "本机→服务器", "G5/G9", "使用", "08_服务器计算与运维.md", "传脚本、启动和监控任务、回传渲染段", "本机 PATH；凭据在系统 SSH 配置，不在归档")
    add("Linux Bash + GNU 工具", "Ubuntu；runuser/nohup/taskset/nice/flock/tr", "服务器命令", "私有 Linux 服务器", "G5/G9", "使用", "08_服务器计算与运维.md", "降权执行、绑核、后台持久、同段互斥、计数与监控", "服务器系统 /usr/bin")
    add("Python 主环境依赖", "CPython 3.12.8；numpy 2.5.5 / scipy 1.18.1 / pillow 13.0.0 / moderngl 5.13.0 / glcontext 3.2.0 / imageio-ffmpeg 0.8.2", "Python 运行时与库", "本机 Windows", "G0–G3/G7/G8/G9", "正式使用", "12_工具软件程序全清单.md", "动作求解、镜头/口型处理、背景检测、合成验收", r"D:\MMD\.renderenv（另有 render_lib 目录）")
    add("MediaPipe 采集环境", "CPython 3.12.8；mediapipe 1.4.0 / numpy 2.3.5 / pillow 13.0.0 / opencv-contrib-python", "Python 运行时与库", "本机 Windows", "G0 采集", "数据链", "02_原片多源动捕与观测数据.md;12_工具软件程序全清单.md", "MediaPipe Pose/Hand 局部观测", r"D:\MMD\pose\.motionenv")
    add("RTM/RTMW 推理目录与 ONNX Runtime", "onnxruntime_directml 1.24.4；flatbuffers 26.12.11；sympy 1.14.0 等", "Python 推理模块", "本机 Windows", "G0/G3", "数据链", "02_原片多源动捕与观测数据.md;12_工具软件程序全清单.md", "RTMW 原姿态观测、UVR 人声模型推理依赖", r"D:\MMD\pose\rtm_lib")
    add("Blender Windows 便携版", "5.2.3 LTS", "3D/脚本宿主", "本机 Windows", "G1–G6", "正式使用", "12_工具软件程序全清单.md", "导入 PMX、构造 stage/physics/表情工程、运行 bpy 脚本", r"D:\MMD\制作工具\blender-5.2.3-windows-x64\blender.exe")
    add("Blender Linux 版", "5.2.3 LTS（2026-10-22 构建）", "3D/脚本宿主", "私有 Linux 服务器", "G5/G9", "正式使用", "08_服务器计算与运维.md;12_工具软件程序全清单.md", "服务器后台加载 concert.py 分段渲染", "/mnt/blander/env/blender-5.2.3-linux-x64/blender")
    add("FFmpeg 本机版", "7.1-essentials_build（gyan.dev，gcc 14.2.0）", "音视频程序", "本机 Windows", "G7/G8/G9", "正式使用", "09_后期合成与成片验收.md;12_工具软件程序全清单.md", "解码计数、抽帧、三版合成、竖屏封装", r"%LOCALAPPDATA%\Hermes Agent CN Desktop\bin\ffmpeg.exe（当时本机 PATH）")
    add("FFmpeg 服务器版", "9.0.2（n9.0.2-17-g2a571b6068）", "音视频程序", "私有 Linux 服务器", "G5/G9", "正式使用", "08_服务器计算与运维.md", "分段渲染损失 H.264 编码、逐段完整解码与校验", "/mnt/blander/bin/ffmpeg")
    add("Mesa llvmpipe", "LLVM 12.0.0，256-bit", "软件 OpenGL 后端", "私有 Linux 服务器", "G5/G9", "正式使用", "08_服务器计算与运维.md", "无独显服务器的 EGL surfaceless 软件光栅化", "/mnt/blander/env（系统 Mesa/EGL 库）")
    add("MMD Tools", "4.5.14（Blender 4.2 兼容包）", "Blender 插件", "本机 Blender", "G1/G2/G3", "正式工程导入", "12_工具软件程序全清单.md", "导入 PMX 材质、骨、形态键与 mmd_material 参数", r"D:\MMD\制作工具\packages\mmd_tools-v4.5.14-bl4.2.zip")
    add("CheryStage", "2.0.0", "Blender 插件", "本机 Blender", "G2 历史", "历史/按需", "12_工具软件程序全清单.md", "旧 MMD 物理/舞台阶段；仅重建旧工程需要", r"D:\MMD\制作工具\packages\CheryStage_v2.0.0.zip")
    add("HJT_Shaders", "1.0.0", "Blender 插件/着色器", "本机 Blender HJT 试验环境", "G3 评估", "仅评估未接入", "07_卡通渲染着色与背景抗闪.md;12_工具软件程序全清单.md", "官方 ZZZ 着色节点试验；缺数据，最终采用自研卡通着色", r"D:\MMD\制作\原生60帧\最终交付\HJT\hjt.zip；来源 https://github.com/GladiusTyrfing/HJT_Shaders")
    add("FlowHMR", "0.4.3 Windows", "三维采集程序", "本机 Windows/CUDA", "G0 采集", "历史采集/非最终依赖", "02_原片多源动捕与观测数据.md;12_工具软件程序全清单.md", "MHR70/局部三维候选采集与 SAM3D 参考", r"D:\MMD\制作工具\packages\FlowHMR-Windows-v0.4.3.zip；已解压 D:\MMD\制作工具\FlowHMR")
    add("RTMPose-m / RTMW-L / YOLOv8n-pose", "RTMPose-m、RTMW-L 384×288、YOLOv8n-pose", "姿态/检测模型", "本机/Python", "G0 观测", "数据链", "02_原片多源动捕与观测数据.md;12_工具软件程序全清单.md", "二维关键点、133 点身体/脚/脸/手与人体框辅助", r"D:\MMD\pose\rtmpose-m.zip、rtmw-l-384.zip、yolov8n-pose.pt")
    add("MediaPipe Pose/Hand Landmarker", "pose_landmarker_full.task / hand_landmarker.task", "采集模型", "本机 .motionenv", "G0 局部观测", "数据链", "02_原片多源动捕与观测数据.md;12_工具软件程序全清单.md", "局部身体三维/像素与手部手势观测", r"D:\MMD\pose\pose_landmarker_full.task、hand_landmarker.task")
    add("UVR-MDX-NET-Voc_FT", "ONNX 人声分离模型，约 66.8 MB", "音频分离模型", "本机 onnxruntime", "G3 表情/口型", "正式前级", "05_面部表情口型与表演层.md;12_工具软件程序全清单.md", "分离母带人声写入 voice.wav，供元音/音节口型", r"D:\MMD\制作\原生60帧\最终交付\面部\UVR-MDX-NET-Voc_FT.onnx")
    add("Visual Studio 2022 C++ Build Tools", "2022 Build Tools / MSVC", "C++ 编译器", "本机 Windows", "G2 物理烘焙", "按需使用", "04_布料物理与三轮增强.md;12_工具软件程序全清单.md", "以 /O2 编译 dance_physics.cpp；只渲染已烘焙工程时不需要", "本机系统安装（系统级编译器）")

    all_cols = list(rows[0].keys())
    out = INDEX / "程序与运行环境清单.csv"
    with out.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=all_cols)
        writer.writeheader()
        writer.writerows(rows)
    print(f"program inventory: {len(rows)} rows -> {out.name}")


def make_full_hash_manifest() -> None:
    out = INDEX / "全量文件SHA256SUMS.txt"
    files = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if path.resolve() == out.resolve():
            continue
        files.append(path)
    files.sort(key=lambda p: p.relative_to(ROOT).as_posix())
    lines = []
    for i, path in enumerate(files, 1):
        rel = path.relative_to(ROOT).as_posix()
        lines.append(f"{sha256(path)}  {rel}\n")
        if i % 2000 == 0:
            print(f"hashed {i}/{len(files)}")
    out.write_text("".join(lines), encoding="utf-8", newline="\n")
    total = sum(p.stat().st_size for p in files)
    print(f"full hashes: {len(files)} files, {total / 1024 / 1024:.1f} MiB -> {out.name}")


if __name__ == "__main__":
    make_script_map()
    make_program_inventory()
    make_full_hash_manifest()
