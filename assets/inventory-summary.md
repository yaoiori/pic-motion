# 效果与脚本盘点

预览 26 个；脚本 22 个。

## 预览


### 人物微动与视差漂移

- 三层视差景深漂移版 / `微信图片_20241011190735_clear__C.mp4` — h264 1920×1080 30/1 fps 8.0s 6106k
- 透明融合视差柔光-六秒版 / `character__012-smooth-light-soft__6s-720p-930k-hevc.mp4` — hevc 1280×720 30/1 fps 6.0s 942k

### 块状吸附还原

- 块状吸附强化A / `character__A-original-strengthened__10s-1000k.mp4` — h264 1918×1080 30/1 fps 10.0s 873k
- 块状逐级吸附还原版 / `character__A-full-restore__10s-1000k.mp4` — h264 1920×1080 30/1 fps 10.0s 922k
- 弧线落地还原版 / `character__C-natural-arc-landing__8s-1000k.mp4` — h264 1920×1080 30/1 fps 8.0s 683k
- 自然还原块状汇聚版 / `character__A-natural-restore__8s-1000k.mp4` — h264 1920×1080 30/1 fps 8.0s 715k
- 轨道光粒环绕汇聚版 / `character__B-glow-orbit__10s-1000k.mp4` — h264 1918×1080 30/1 fps 10.0s 908k

### 多效串联综合融合

- AB块状光粒顺序串联版 / `character__AB-sequential-chain__12s-hevc.mp4` — hevc 1918×1080 30/1 fps 12.0s 9145k
- 三效合并幅度三版 / `character__5-combined-grand-wave__10s-hevc.mp4` — hevc 1918×1080 30/1 fps 10.0s 858k
- 块面拖尾游丝光尾-八秒60帧版 / `character__wisp-block-tail__8s-720p60-hevc.mp4` — hevc 1280×720 60/1 fps 8.0s 4887k
- 轨道块影环绕扫光-八秒60帧版 / `character__orbit-block-sweep__8s-720p60-hevc.mp4` — hevc 1280×720 60/1 fps 8.0s 6050k
- 镜像块状游丝环绕扫光-十六秒版 / `character__10-mirror-block-wisp-orbit-sweep__16s-720p-900k-hevc.mp4` — hevc 1280×720 30/1 fps 16.0s 828k

### 推荐特效

- 人物微动加强三版 / `character__5-motion-drift-head-wave-1000k__10s-hevc.mp4` — hevc 1918×1080 30/1 fps 10.0s 1000k
- 晨光金瓣花瓣-八秒版 / `character__mist-03-warm-dawn-golden-petals__8s-720p-hq-hevc.mp4` — hevc 1280×720 30/1 fps 8.0s 2305k
- 游丝弧带层次扫光-八秒60帧版 / `character__wisp-arc-ribbon__8s-720p60-hevc.mp4` — hevc 1280×720 60/1 fps 8.0s 6256k

### 柔光雾霭散景

- 星河流萤极光-八秒版 / `character__mist-02-galaxy-firefly-river__8s-720p-hq-hevc.mp4` — hevc 1280×720 30/1 fps 8.0s 2390k
- 暖雾轮廓散景上浮-八秒版 / `character__03-rim-flake-bokeh-rise__8s-720p-900k-hevc.mp4` — hevc 1280×720 30/1 fps 8.0s 921k
- 柔雾散景低幅柔光-八秒60帧版 / `character__bokeh-soft-mist__8s-720p60-hevc.mp4` — hevc 1280×720 60/1 fps 8.0s 6329k
- 琉璃水镜涟漪-八秒版 / `character__mist-04-glass-water-mirror-moon__8s-720p-hq-hevc.mp4` — hevc 1280×720 30/1 fps 8.0s 2540k
- 霓虹流光散景-八秒版 / `character__mist-05-neon-night-light-wings__8s-720p-hq-hevc.mp4` — hevc 1280×720 30/1 fps 8.0s 2555k

### 波浪流体与轻故障

- 微风故障流体-八秒慢版 / `character__9-breeze-glitch-fluid-petal-mirror__8s-720p-900k-hevc.mp4` — hevc 1280×720 30/1 fps 8.0s 910k
- 流体波纹色散版 / `character__5-fluid-waves__10s-1000k.mp4` — h264 1920×1080 30/1 fps 10.0s 893k

### 粒子弧线与花瓣碎片

- 块状流体花瓣-八秒慢版 / `character__1-block-fluid-petal__8s-720p-900k-hevc.mp4` — hevc 1280×720 30/1 fps 8.0s 892k
- 弧形像素汇聚版 / `particle-assemble__accepted.mp4` — h264 1920×1080 30/1 fps 8.0s 4554k
- 径向碎片扩散回收版 / `character__2-radial-shatter__5s-2x-hevc-1100k.mp4` — hevc 1918×1080 30/1 fps 5.0s 1029k
- 慢散快收周期B / `cycle-B-slow-drift-fast-depth-back-hevc.mp4` — hevc 1918×1080 30/1 fps 7.5s 1143k

## 脚本


### check_mist_motion_continuity.py (40 行)
常量：
- `OUT = Path(r"J:\壁纸大全\wallpaper effects\animated-mist-five-fusion")`
- `NO_WINDOW = 0x08000000 | 0x00000200`
关键字符串：
- `J:\壁纸大全\wallpaper effects\animated-mist-five-fusion`
- `*.mp4`

### render_ab_sequential_chain.py (254 行)
常量：
- `SRC = Path(r'J:\壁纸大全\wallpaper effects')`
- `OUT = SRC / 'animated-wallpaper-ab-sequential-chain'`
- `BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')`
- `FRAMES = BUILD / 'frames-ab-sequential-chain'`
- `FPS = 30`
- `DURATION = 12.0`
- `FRAMES_COUNT = int(round(FPS * DURATION))`
- `HOLD_A_START = 0.35`
- `A_DISPERSE = 2.15`
- `A_RESTORE = 2.6`
- `BRIDGE = 0.65`
- `B_DISPERSE = 2.25`
- `B_RESTORE = 3.5`
- `HOLD_B_END = 0.5`
- `A_START = HOLD_A_START`
- `A_PEAK = A_START + A_DISPERSE`
- `A_END = A_PEAK + A_RESTORE`
- `B_START = A_END + BRIDGE`
- `B_PEAK = B_START + B_DISPERSE`
- `B_END = B_PEAK + B_RESTORE`
函数：source_image, run, safe_size, clamp01, ease_out_cubic, ease_in_out_cubic, smoothstep, phase_state, block_delay, block_scatter, build_blocks, render_frame, render_mp4, main
关键字符串：
- `J:\壁纸大全\wallpaper effects`
- `character__AB-sequential-chain__12s-hevc.mp4`

### render_assemble_tweaks.py (188 行)
常量：
- `SRC = Path(r'J:\壁纸大全\wallpaper effects')`
- `OUT = SRC / 'animated-wallpaper-assemble-tweaks'`
- `BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')`
- `FRAMES = BUILD / 'frames-assemble-tweaks'`
- `FPS = 30`
- `DURATION = 10`
- `FRAMES_COUNT = FPS * DURATION`
- `TARGET_BITRATE = '1000k'`
- `VARIANTS = [('A-full-restore', '像素汇聚：首尾完整还原原图，弧形回收'), ('B-glow-orbit', '像素汇聚：光粒轨道环绕，完整还原原图'), ('C-slow-rise', '像素汇聚：慢起慢落与轻微视差，完整还原原图')]`
函数：source_image, run, safe_size, load_arr, smooth_cycle, eased, vignette, assemble_blocks, add_overlay, render_frame, render_variant, main
关键字符串：
- `J:\壁纸大全\wallpaper effects`
- `character__`
- `__10s-1000k.mp4`

### render_block_assemble_strengthened.py (178 行)
常量：
- `SRC = Path(r'J:\壁纸大全\wallpaper effects')`
- `OUT = SRC / 'animated-wallpaper-block-assemble-strengthened'`
- `BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')`
- `FRAMES = BUILD / 'frames-block-assemble-strengthened'`
- `FPS = 30`
- `DURATION = 10`
- `FRAMES_COUNT = FPS * DURATION`
- `TARGET_BITRATE = '1000k'`
- `VARIANTS = [('A-original-strengthened', '保留原始块状汇聚动感，首尾帧完整还原'), ('C-better-arc-and-tail', '弧线偏移和残影增强，尾帧强制归零还原')]`
函数：source_image, run, safe_size, load_arr, cycle, vignette, restore_guard, blocks_assemble, add_ghost, render_frame, render_variant, main
关键字符串：
- `J:\壁纸大全\wallpaper effects`
- `character__`
- `__10s-1000k.mp4`

### render_combined.py (285 行)
常量：
- `BASE = Path(r"D:\静图变动图\制作设计\成片档案\04-波浪流体与轻故障\流体波纹色散版\render-work\base-frame-0.png")`
- `SOURCE = Path(r"D:\静图变动图\videos\04-波浪流体与轻故障\流体波纹色散版\character__5-fluid-waves__10s-1000k.mp4")`
- `ROOT = Path(r"D:\静图变动图\videos\07-多效串联综合融合\三效合并幅度三版")`
- `WORK = Path(r"D:\静图变动图\制作设计\成片档案\07-多效串联综合融合\三效合并幅度三版\render-work")`
- `N = 300`
- `PRESETS = {
    "light": {
        "label": "light", "wave": 3.0, "chroma": 1.4, "mist": 0.22,
        "zoom": 0.0015, "particles": make_particles(28, 901, 8),
        "particleAlpha": 0.36, "halo": 0.20, "core": 0.24,
        "file": "character__5-combined-light-wave__10s-hevc.mp4",
    },
    "medium": {
        "label": "medium", "wave": 5.0, "chroma": 2.3, "mist": 0.28,
        "zoom": 0.0022, "particles": make_particles(38, 902, 10),
        "particleAlpha": 0.48, "halo": 0.27, "core": 0.31,
        "file": "character__5-combined-medium-wave__10s-hevc.mp4",
    },
    "grand": {
        "label": "grand", "wave": 7.2, "chroma": 3.2, "mist": 0.34,
        "zoom": 0.003, "particles": make_particles(50, 903, 12),
        "particleAlpha": 0.60, "halo": 0.34, "core": 0.38,
        "file": "character__5-combined-grand-wave__10s-hevc.mp4",
    },
}`
参数：
- `parser.add_argument("mode", choices=["pilot", "render"])`
函数：imread_unicode, imwrite_unicode, smoothstep, timing, fast_blur, warp_breath, wave_displace, shift_channel, chroma_outside, mist_overlay, make_particles, particles_overlay, streak_overlay, render_frame, pilot, encode_scheme, render
关键字符串：
- `D:\静图变动图\制作设计\成片档案\04-波浪流体与轻故障\流体波纹色散版\render-work\base-frame-0.png`
- `D:\静图变动图\videos\04-波浪流体与轻故障\流体波纹色散版\character__5-fluid-waves__10s-1000k.mp4`
- `D:\静图变动图\videos\07-多效串联综合融合\三效合并幅度三版`
- `D:\静图变动图\制作设计\成片档案\07-多效串联综合融合\三效合并幅度三版\render-work`
- `character__5-combined-light-wave__10s-hevc.mp4`
- `character__5-combined-medium-wave__10s-hevc.mp4`
- `character__5-combined-grand-wave__10s-hevc.mp4`

### render_head_1000k.py (301 行)
常量：
- `BASE = Path(r"D:\静图变动图\制作设计\成片档案\04-波浪流体与轻故障\流体波纹色散版\render-work\base-frame-0.png")`
- `SOURCE = Path(r"D:\静图变动图\videos\04-波浪流体与轻故障\流体波纹色散版\character__5-fluid-waves__10s-1000k.mp4")`
- `ROOT = Path(r"D:\静图变动图\videos\03-人物微动与视差漂移\drift-head-1000k")`
- `WORK = Path(r"D:\静图变动图\制作设计\成片档案\03-人物微动与视差漂移\drift-head-1000k\render-work")`
- `N = 300`
- `PRESETS = {
    "drift-head-1000k": {
        "file": "character__5-motion-drift-head-wave-1000k__10s-hevc.mp4",
        "wave": 9.2, "midWave": 4.0, "headWave": 3.2, "chroma": 3.0, "mist": 0.33,
        "zoom": 0.005, "rot": 0.45, "dx": 4.0, "dy": 2.2, "ripple": 2.0,
        "particles": make_particles(50, 1102, 12), "particleAlpha": 0.62,
        "halo": 0.34, "core": 0.38, "streaks": 3, "phase": 1.7,
    },
}`
参数：
- `parser.add_argument("mode", choices=["pilot", "render"])`
函数：imread_unicode, imwrite_unicode, smoothstep, timing, fast_blur, character_motion, background_wave, shift_channel, chroma_outside, mist_overlay, make_particles, particles_overlay, streak_overlay, render_frame, pilot, encode_scheme, render
关键字符串：
- `D:\静图变动图\制作设计\成片档案\04-波浪流体与轻故障\流体波纹色散版\render-work\base-frame-0.png`
- `D:\静图变动图\videos\04-波浪流体与轻故障\流体波纹色散版\character__5-fluid-waves__10s-1000k.mp4`
- `D:\静图变动图\videos\03-人物微动与视差漂移\drift-head-1000k`
- `D:\静图变动图\制作设计\成片档案\03-人物微动与视差漂移\drift-head-1000k\render-work`
- `character__5-motion-drift-head-wave-1000k__10s-hevc.mp4`

### render_mist_five_fusion.py (587 行)
常量：
- `SRC_IMAGE = Path(r"J:\壁纸大全\wallpaper effects\微信图片_20241011190735_clear.png")`
- `OUT = Path(r"J:\壁纸大全\wallpaper effects\animated-mist-five-fusion")`
- `BUILD = Path(r"C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat\mist-five-fusion")`
- `QA = BUILD / "qa"`
- `LOG_DIR = BUILD / "logs"`
- `RESULT = BUILD / "render-result-mist-five-fusion.json"`
- `FPS = 30`
- `DURATION = 8.0`
- `FRAMES_COUNT = int(round(FPS * DURATION))`
- `NO_WINDOW = 0x08000000 | 0x00000200`
- `UU = (xx_g / W).astype(np.float32)`
- `VV = (yy_g / H).astype(np.float32)`
- `LU = (lx_g / LW).astype(np.float32)`
- `LV = (ly_g / LH).astype(np.float32)`
- `FACE_MASK = ellipse_mask(UU, VV, 0.50, 0.405, 0.145, 0.205, 16)`
- `BODY_MASK = ellipse_mask(UU, VV, 0.50, 0.58, 0.245, 0.39, 26)`
- `SUBJECT_MASK = np.clip(FACE_MASK * 0.92 + BODY_MASK * 0.62, 0.0, 1.0)`
- `OUTSIDE_MASK = 1.0 - SUBJECT_MASK`
- `PARTICLE_KEEP = np.clip(1.0 - FACE_MASK * 0.94 - BODY_MASK * 0.34, 0.10, 1.0)`
- `PARTICLE_KEEP_IMG = Image.fromarray((PARTICLE_KEEP * 255).astype(np.uint8), "L")`
参数：
- `parser.add_argument("--bench", action="store_true")`
- `parser.add_argument("--only", default="")`
函数：ellipse_mask, load_base, clamp01, smoothstep, phase, story, halo, camera_fluid_remap, make_grade, add_fog, add_rays, add_caustics, add_ripples, add_sweep, make_rim_color, add_rim, make_particle_state, mask_layer, draw_ribbons, draw_light_wings, draw_particles, render_frame, run_no_window, probe, contact_sheet, render_video, bench, main
关键字符串：
- `J:\壁纸大全\wallpaper effects\微信图片_20241011190735_clear.png`
- `J:\壁纸大全\wallpaper effects\animated-mist-five-fusion`
- `character__mist-`
- `__8s-720p-hq-hevc.mp4`

### render_motion.py (301 行)
常量：
- `BASE = Path(r"D:\静图变动图\制作设计\成片档案\04-波浪流体与轻故障\流体波纹色散版\render-work\base-frame-0.png")`
- `SOURCE = Path(r"D:\静图变动图\videos\04-波浪流体与轻故障\流体波纹色散版\character__5-fluid-waves__10s-1000k.mp4")`
- `ROOT = Path(r"D:\静图变动图\videos\03-人物微动与视差漂移\人物微动加强三版")`
- `WORK = Path(r"D:\静图变动图\制作设计\成片档案\03-人物微动与视差漂移\人物微动加强三版\render-work")`
- `N = 300`
- `PRESETS = {
    "breath": {
        "file": "character__5-motion-breath-wave__10s-hevc.mp4",
        "wave": 7.8, "chroma": 2.6, "mist": 0.30,
        "zoom": 0.004, "rot": 0.35, "dx": 2.5, "dy": 1.8, "ripple": 1.6,
        "particles": make_particles(42, 1101, 11), "particleAlpha": 0.56,
        "halo": 0.30, "core": 0.34, "streaks": 2, "phase": 0.0,
    },
    "drift": {
        "file": "character__5-motion-drift-wave__10s-hevc.mp4",
        "wave": 9.2, "chroma": 3.0, "mist": 0.33,
        "zoom": 0.005, "rot": 0.45, "dx": 4.0, "dy": 2.2, "ripple": 2.0,
        "particles": make_particles(50, 1102, 12), "particleAlpha": 0.62,
        "halo": 0.34, "core": 0.38, "streaks": 3, "phase": 1.7,
    },
    "relax": {
        "file": "character__5-motion-relax-wave__10s-hevc.mp4",
        "wave": 10.5, "chroma": 3.4, "mist": 0.36,
        "zoom": 0.006, "rot": 0.50, "dx": 3.2, "dy": 2.6, "ripple": 2.4,
        "particles": make_particles(56, 1103, 13), "particleAlpha": 0.66,
        "halo": 0.38, "core": 0.42, "streaks": 3, "phase": 3.1,
    },
}`
参数：
- `parser.add_argument("mode", choices=["pilot", "render"])`
函数：imread_unicode, imwrite_unicode, smoothstep, timing, fast_blur, character_motion, background_wave, shift_channel, chroma_outside, mist_overlay, make_particles, particles_overlay, streak_overlay, render_frame, pilot, encode_scheme, render
关键字符串：
- `D:\静图变动图\制作设计\成片档案\04-波浪流体与轻故障\流体波纹色散版\render-work\base-frame-0.png`
- `D:\静图变动图\videos\04-波浪流体与轻故障\流体波纹色散版\character__5-fluid-waves__10s-1000k.mp4`
- `D:\静图变动图\videos\03-人物微动与视差漂移\人物微动加强三版`
- `D:\静图变动图\制作设计\成片档案\03-人物微动与视差漂移\人物微动加强三版\render-work`
- `character__5-motion-breath-wave__10s-hevc.mp4`
- `character__5-motion-drift-wave__10s-hevc.mp4`
- `character__5-motion-relax-wave__10s-hevc.mp4`

### render_multi_effect_ten_slow.py (469 行)
常量：
- `SRC = Path(r'J:\壁纸大全\wallpaper effects')`
- `OUT = SRC / 'animated-wallpaper-multi-effect-ten-slow-16s'`
- `BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')`
- `FRAMES = BUILD / 'frames-multi-effect-ten-slow-16s'`
- `QA = BUILD / 'qa-multi-effect-ten-slow-16s'`
- `RESULT = BUILD / 'render-result-multi-effect-ten-slow-16s.json'`
- `FPS = 30`
- `DURATION = 16.0`
- `FRAMES_COUNT = int(round(FPS * DURATION))`
- `TARGET_BITRATE = '900k'`
- `MAX_BITRATE = '1040k'`
- `BUF_SIZE = '1100k'`
- `VIDEO_BITRATE_LIMIT = 1100000`
- `FORMAT_BITRATE_LIMIT = 1100000`
- `SEGMENT = 3.2`
- `FADE = 1.25`
- `SLOW = 0.38`
- `INTRO_HOLD = 0.9`
- `VARIANTS = [('1-block-fluid-petal-orbit-breeze', ['block', 'fluid', 'petal', 'orbit', 'breeze'], 1101), ('2-mirror-breeze-glow-petal-sweep', ['mirror', 'breeze', 'glow', 'petal', 'sweep'], 1202), ('3-fluid-sweep-orbit-wisp-petal', ['fluid', 'sweep', 'orbit', 'wisp', 'petal'], 1303), ('4-block-breeze-petal-glitch-glow', ['block', 'breeze', 'petal', 'glitch', 'glow'], 1404), ('5-mirror-fluid-sweep-glow-orbit', ['mirror', 'fluid', 'sweep', 'glow', 'orbit'], 1505), ('6-petal-orbit-breeze-block-wisp', ['petal',`
函数：source_image, clamp01, smoothstep, segment_weight, load_base, vignette, ambient_zoom, ambient_wave, draw_particles, block_effect, fluid_effect, mirror_effect, glitch_effect, punch_effect, breeze_effect, sweep_effect, glow_effect, render_effect, render_frame, probe, extract_frame, render_variant, preview_contacts, main
关键字符串：
- `J:\壁纸大全\wallpaper effects`
- `character__`
- `__16s-720p-900k-hevc.mp4`

### render_natural_restore_mirror.py (178 行)
常量：
- `SRC = Path(r'J:\壁纸大全\wallpaper effects')`
- `OUT = SRC / 'animated-wallpaper-strengthened-natural-restore-mirror'`
- `BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')`
- `FRAMES = BUILD / 'frames-natural-restore-mirror'`
- `FPS = 30`
- `DURATION = 8`
- `FRAMES_COUNT = FPS * DURATION`
- `TARGET_BITRATE = '1000k'`
- `VARIANTS = [('A-natural-restore', 'A 原始块状汇聚：前段稍快，结尾用原图交叉淡化自然还原'), ('B-natural-slow-landing', 'B 慢速落地：中段回收更稳，结尾完整原图稳定段更长'), ('C-natural-arc-landing', 'C 弧线偏移：保留弧线动感，结尾弧线和残影同步归零后还原')]`
函数：source_image, run, safe_size, load_arr, motion_curve, restore_weight, blocks_assemble, add_ghost, vignette, render_frame, render_variant, main
关键字符串：
- `J:\壁纸大全\wallpaper effects`
- `character__`
- `s-1000k.mp4`

### render_orbit_block_sweep_8s60.py (760 行)
常量：
- `SRC = Path(r"J:\壁纸大全\wallpaper effects\微信图片_20241011190735_clear.png")`
- `ROOT = Path(r"D:\静图变动图\候选重做-07融合丝滑三版-20261226")`
- `VIDEO_ROOT = ROOT / "videos" / "07-多效串联综合融合"`
- `QA_ROOT = ROOT / "制作设计" / "qa"`
- `LOG_ROOT = ROOT / "logs"`
- `FPS = 60`
- `DURATION = 8.0`
- `FRAMES = int(round(FPS * DURATION))`
- `SS = 2`
- `NO_WINDOW_FLAGS = 0x08000000 | 0x00000200`
- `VARIANTS = [{'key': 'block-sweep-wisp', 'folder': '01-弧块扫光游丝同轨', 'title': '弧块扫光游丝同轨', 'seed': 4101, 'extra': 'wisp'}, {'key': 'orbit-block-sweep', 'folder': '02-轨道块影环绕扫光', 'title': '轨道块影环绕扫光', 'seed': 4202, 'extra': 'orbit'}, {'key': 'depth-block-bokeh-sweep', 'folder': '03-景深块面散景扫光', 'title': '景深块面散景扫光', 'seed': 4303, 'extra': 'bokeh'}]`
- `BASE_PIL = Image.open(SRC).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)`
- `BASE_RGB = np.asarray(BASE_PIL).astype(np.float32)`
- `VIGNETTE = np.stack(
    [1 - _dark * 0.13, 1 - _dark * 0.13, 1 - _dark * 0.10], axis=-1
).astype(np.float32)`
- `BASE_VIGNETTED = BASE_RGB * VIGNETTE`
- `OUTSIDE_SUBJECT = np.clip((_dprot - 0.72) / 0.72, 0.0, 1.0).astype(np.float32)`
- `DIAG = _u + 0.55 * _v`
参数：
- `parser.add_argument("--preview", action="store_true")`
- `parser.add_argument("--only", nargs="*", default=[v["key"] for v in VARIANTS])`
函数：suppress_error_dialogs, clamp01, smooth, smoother, timeline, ellipse_point, bezier2, hidden_startupinfo, run_hidden, feather_alpha, build_tiles, warp_tile, render_blocks, apply_sweep, new_ss_layer, finish_ss_layer, glow_composite, draw_trail, build_wisps, render_wisps, build_orbit, render_orbit, build_bokeh, render_bokeh, parallax_base, build_state, render_frame, make_preview, ffprobe_json, motion_metrics, render_video, main
关键字符串：
- `J:\壁纸大全\wallpaper effects\微信图片_20241011190735_clear.png`
- `D:\静图变动图\候选重做-07融合丝滑三版-20261226`
- `character__`
- `__8s-720p60-hevc.mp4`

### render_rim_smooth_three.py (314 行)
常量：
- `BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')`
- `SRC = ten.SRC`
- `OUT = SRC / 'animated-wallpaper-rim-smooth-three'`
- `FRAMES = BUILD / 'frames-rim-smooth-three'`
- `QA = BUILD / 'qa-rim-smooth-three'`
- `FPS = 30`
- `T = 8.0`
- `FRAMES_COUNT = int(round(FPS * T))`
- `TARGET_BITRATE = ten.TARGET_BITRATE`
- `MAX_BITRATE = ten.MAX_BITRATE`
- `BUF_SIZE = ten.BUF_SIZE`
- `VIDEO_LIMIT = ten.VIDEO_BITRATE_LIMIT`
- `FORMAT_LIMIT = ten.FORMAT_BITRATE_LIMIT`
- `MASK = np.asarray(Image.fromarray((_mask * 255).astype(np.uint8), 'L')
                  .filter(ImageFilter.GaussianBlur(radius=18)), dtype=np.float32) / 255.0`
- `_MASK_BLUR = np.asarray(Image.fromarray((_mask * 255).astype(np.uint8), 'L')
                        .filter(ImageFilter.GaussianBlur(radius=12)), dtype=np.float32) / 255.0`
- `RIM = np.clip(MASK - _MASK_BLUR, 0, 1)`
- `TAIL_LEN = 2.8`
- `MID_IN = 3.4`
- `MID_LEN = 1.5`
- `VARIANTS = [
    Variant('01-rim-flake-mote-rise', 7201, 'mote'),
    Variant('02-rim-flake-warm-ribbon', 7202, 'ribbon'),
    Variant('03-rim-flake-bokeh-rise', 7203, 'bokeh'),
]`
函数：clamp01, smoothstep, env, mid_weight, fog_veil, sheen_sweep, ribbon_rows, rim_highlight, frost_flakes, translucent_bokeh, flow_ribbon, rising_motes, render_mp4, main
关键字符串：
- `character__`
- `__8s-720p-900k-hevc.mp4`

### render_shatter_restore_cycle_v2.py (331 行)
常量：
- `SRC = Path(r'J:\壁纸大全\wallpaper effects')`
- `OUT = SRC / 'animated-wallpaper-shatter-restore-cycle-v2-slow-out-fast-back'`
- `BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')`
- `FRAMES = BUILD / 'frames-shatter-restore-cycle-v2'`
- `FPS = 30`
- `DURATION = 7.5`
- `FRAMES_COUNT = int(FPS * DURATION)`
- `TARGET_BITRATE = '1000k'`
- `HOLD_START = 0.5`
- `OUT_TIME = 3.6`
- `PEAK_HOLD = 0.25`
- `BACK_TIME = 2.65`
- `HOLD_END = 0.5`
- `VARIANTS = [('A-slow-out-fast-arc-back', '缓慢径向消散，快速弧线吸附回流'), ('B-slow-drift-fast-depth-back', '缓慢景深漂流消散，快速风向回收并提前恢复清晰')]`
函数：source_image, run, safe_size, clamp01, ease_out_cubic, ease_in_out_cubic, smoothstep, timeline, build_blocks, block_scatter, render_frame, render_variant, main
关键字符串：
- `J:\壁纸大全\wallpaper effects`
- `character__`
- `s-1000k.mp4`

### render_six_wallpapers.py (282 行)
常量：
- `SRC = Path(r'J:\壁纸大全\wallpaper effects')`
- `OUT = SRC / 'animated-wallpaper-six-variants'`
- `BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')`
- `FRAMES = BUILD / 'frames-six-variants'`
- `FPS = 30`
- `DURATION = 10`
- `FRAMES_COUNT = FPS * DURATION`
- `TARGET_BITRATE = '1000k'`
- `VARIANTS = [('1-block-assemble', '像素碎片弧形汇聚/消散'), ('2-radial-shatter', '中心径向碎片扩散与回收'), ('3-petal-particles', '花瓣与光粒环绕漂浮'), ('4-mirror-puzzle', '镜像切片拼图开合'), ('5-fluid-waves', '流体波纹与色散扭曲'), ('6-cinematic-punch', '电影镜头冲击、辉光与速度残影')]`
函数：source_image, run, safe_size, load_arr, cycle, vignette, blocks_assemble, radial_shatter, petal_particles, mirror_puzzle, fluid_waves, cinematic_punch, render_frame, render_variant, main
关键字符串：
- `J:\壁纸大全\wallpaper effects`
- `character__`
- `__10s-1000k.mp4`

### render_smooth_light_soft.py (363 行)
常量：
- `BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build\parallax-smooth-light-three')`
- `SRC_IMAGE = Path(r'J:\壁纸大全\wallpaper effects\微信图片_20241011190735_clear.png')`
- `OUT = Path(r'J:\壁纸大全\wallpaper effects\animated-parallax-six-smooth-light-three')`
- `FRAMES = BUILD / 'frames'`
- `QA = BUILD / 'qa'`
- `RESULT = BUILD / 'render-result-parallax-smooth-light.json'`
- `FPS = 30`
- `T = 6.0`
- `SLOW_PERIOD = 6.0`
- `LIGHT_PERIOD = 6.0`
- `FRAMES_COUNT = int(round(FPS * T))`
- `TARGET_BITRATE = '930k'`
- `MAX_BITRATE = '1060k'`
- `BUF_SIZE = '1100k'`
- `LIMIT_BPS = 1100000`
- `CENTER_MASK = np.clip(1.0 - np.sqrt(((UU - 0.50) / 0.34) ** 2 + ((VV - 0.50) / 0.42) ** 2), 0, 1)`
- `OUTSIDE_MASK = 1.0 - CENTER_MASK * 0.82`
- `LAYERS = build_layers(BASE_IMG)`
- `VARIANTS = [
    Variant('012-smooth-light-calm', 6301, 0.008, (1.060, 1.040, 1.032), 0.38, 0.40, 0.28, 0.08, 18, False, 20, False),
    Variant('012-smooth-light-balance', 6302, 0.010, (1.058, 1.038, 1.030), 0.44, 0.48, 0.32, 0.10, 24, True, 26, True),
    Variant('012-smooth-light-soft', 6303, 0.012, (1.056, 1.036, 1.028), 0.48, 0.54, 0.36, 0.12, 28, True, 32, True),
]`
函数：clamp01, smoothstep, load_base, build_layers, shift_layer, warm_band, cool_sweep, soft_fog, translucent_veil, draw_bokeh, draw_orbit, vignette, probe, render_mp4, preview_frames, main
关键字符串：
- `J:\壁纸大全\wallpaper effects\微信图片_20241011190735_clear.png`
- `J:\壁纸大全\wallpaper effects\animated-parallax-six-smooth-light-three`
- `character__`
- `__6s-720p-930k-hevc.mp4`

### render_v10_16s.py (100 行)
常量：
- `BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')`
- `NAME = '10-mirror-block-wisp-orbit-sweep'`
- `SCHEDULE = ['mirror', 'block', 'wisp', 'orbit', 'sweep']`
- `SEED = 2010`
- `DURATION = 16.0`
- `FPS = ten.FPS`
- `FRAMES_COUNT = int(round(FPS * DURATION))`
- `OUT = ten.OUT`
- `FRAMES = BUILD / 'frames-v10-16s'`
- `QA = BUILD / 'qa-v10-16s'`
关键字符串：
- `character__`
- `__16s-720p-900k-hevc.mp4`

### render_v1_first_half.py (115 行)
常量：
- `BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')`
- `DURATION = 8.0`
- `FPS = ten.FPS`
- `FRAMES_COUNT = int(round(FPS * DURATION))`
- `SEGMENT = DURATION / 3.0`
- `FADE = 1.0`
- `NAME = '1-block-fluid-petal-first-half'`
- `SCHEDULE = ['block', 'fluid', 'petal']`
- `SEED = 1101`
- `OUT = ten.OUT`
- `FRAMES = BUILD / 'frames-v1-first-half'`
- `QA = BUILD / 'qa-v1-first-half'`
关键字符串：
- `character__1-block-fluid-petal__8s-720p-900k-hevc.mp4`

### render_v9_8s.py (116 行)
常量：
- `BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')`
- `NAME = '9-breeze-glitch-fluid-petal-mirror'`
- `SCHEDULE = ['breeze', 'glitch', 'fluid', 'petal', 'mirror']`
- `SEED = 1909`
- `DURATION = 8.0`
- `FPS = ten.FPS`
- `FRAMES_COUNT = int(round(FPS * DURATION))`
- `OUT = ten.OUT`
- `FRAMES = BUILD / 'frames-v9-8s'`
- `QA = BUILD / 'qa-v9-8s'`
关键字符串：
- `character__9-breeze-glitch-fluid-petal-mirror__8s-720p-900k-hevc.mp4`
- `character__9-breeze-glitch-fluid-petal-mirror__16s-720p-900k-hevc.mp4`

### render_wallpaper_particle.py (179 行)
常量：
- `SRC = Path(r'J:\壁纸大全\wallpaper effects')`
- `OUT = SRC / 'animated-wallpaper-particle'`
- `BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')`
- `FRAMES = BUILD / 'frames-particle'`
- `FPS = 30`
- `DURATION = 8`
- `FRAMES_COUNT = FPS * DURATION`
函数：source_image, run, safe_size, ease_in_out, make_frame, aura_rgb, main
关键字符串：
- `J:\壁纸大全\wallpaper effects`
- `wukong__particle-assemble.mp4`

### render_wallpapers.py (252 行)
常量：
- `SRC = Path(r'J:\壁纸大全\wallpaper effects')`
- `OUT = SRC / 'animated-wallpapers-parallax'`
- `BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')`
- `FRAMES = BUILD / 'frames-parallax'`
- `FPS = 30`
- `DURATION = 8`
- `FRAMES_COUNT = FPS * DURATION`
- `LAYER_CROP = 1.22`
- `SAT_PUNCH = 0.16`
- `CON_PUNCH = 0.1`
函数：run, load_image, safe_size, build_layers, shift_layer, make_parallax_frame, draw_particles, render_video, probe, main
关键字符串：
- `J:\壁纸大全\wallpaper effects`
- `.mp4`

### repair_strengthened_tail.py (165 行)
常量：
- `SRC = Path(r'J:\壁纸大全\wallpaper effects')`
- `OUT = SRC / 'animated-wallpaper-block-assemble-strengthened'`
- `BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')`
- `FRAMES = BUILD / 'frames-strengthened-tail-repair'`
- `FPS = 30`
- `DURATION = 10`
- `FRAMES_COUNT = FPS * DURATION`
- `TARGET_BITRATE = '1000k'`
- `VARIANTS = [('A-original-strengthened', '保留原始块状汇聚动感，首尾帧完整还原'), ('C-better-arc-and-tail', '弧线偏移和残影增强，尾帧强制归零还原')]`
函数：source_image, run, safe_size, load_arr, cycle, is_edge, blocks_assemble, add_ghost, vignette, render_frame, render_variant, main
关键字符串：
- `J:\壁纸大全\wallpaper effects`
- `character__`
- `__10s-1000k.mp4`

### transcode_radial_2x_lowbitrate.py (134 行)
常量：
- `SRC_DIR = Path(r'D:\静图变动图\videos\02-粒子弧线与花瓣碎片\径向碎片扩散回收版')`
- `BACKUP = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build\source-backup-radial-2x')`
- `SRC = BACKUP / 'character__2-radial-shatter__10s-1000k.mp4'`
- `CURRENT = SRC_DIR / 'character__2-radial-shatter__5s-2x-hevc.mp4'`
- `HQ_BACKUP = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build\high-quality-hevc-backup-radial-2x')`
- `BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')`
- `STAGE = BUILD / 'speed2-lowbitrate-radial'`
- `OUT = STAGE / 'character__2-radial-shatter__5s-2x-hevc-1100k.mp4'`
- `LOG = BUILD / 'radial-2x-lowbitrate-transcode.log'`
- `TARGET_DURATION = 10.0 / 2.0`
- `MAX_VIDEO_BITRATE = 1100000`
- `TOLERANCE = 0.12`
函数：probe, extract_last_frame, main
关键字符串：
- `D:\静图变动图\videos\02-粒子弧线与花瓣碎片\径向碎片扩散回收版`
- `character__2-radial-shatter__10s-1000k.mp4`
- `character__2-radial-shatter__5s-2x-hevc.mp4`
- `character__2-radial-shatter__5s-2x-hevc-1100k.mp4`