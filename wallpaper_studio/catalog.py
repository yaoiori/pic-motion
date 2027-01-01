# -*- coding: utf-8 -*-
"""Wallpaper Motion 0.53 效果目录。

UI 只展示中文分类名和效果名；id 是稳定的内部标识，不显示数字编号。
engine 描述历史渲染脚本的适配方式，所有正式效果均来自已确认预览与本地脚本。
"""
from __future__ import annotations

from copy import deepcopy

from .runtime_contract import (
    RUNTIME_VIDEO,
    ROUTE_PRERENDERED_VIDEO,
    RUNTIME_KINDS,
    OUTPUT_ROUTES,
)

VERSION = "0.53"
# 版本序列口径：0.5 之后使用 0.51、0.52 递增，不再使用 0.5.1、0.5.2 这类补丁号。
AUTHOR = "https://github.com/yaoiori"
AUTHOR_TOOLS_URL = "https://github.com/yaoiori?tab=repositories"
# GitHub 资料页当前 blog 字段为空；核实到独立个人网站后只需在此填入网址。
AUTHOR_WEBSITE_URL = ""
AUTHOR_HOME_URL = AUTHOR_WEBSITE_URL or AUTHOR
EMAIL = "77308456@qq.com"
REPO_URL = "https://github.com/yaoiori/pic-motion"
RELEASES_URL = REPO_URL + "/releases"
ISSUES_URL = REPO_URL + "/issues/new/choose"

CATEGORIES = [
    "块状吸附还原",
    "粒子弧线与花瓣碎片",
    "人物微动与视差漂移",
    "波浪流体与轻故障",
    "柔光雾霭散景",
    "多效串联综合融合",
    "推荐特效",
]


def _e(
    eid: str,
    category: str,
    name: str,
    preview_source: str,
    script: str,
    adapter: str,
    *,
    duration: float,
    fps: int,
    description: str,
    output_match: str,
    variant: str | None = None,
    schedule: list[str] | None = None,
    seed: int | None = None,
    render_duration: float | None = None,
    timeline_duration: float | None = None,
    segment: float | None = None,
    fade: float | None = None,
    native_size: list[int] | None = None,
    render_size: str = "target",
    tags: list[str] | None = None,
    runtime: str = RUNTIME_VIDEO,
    output_route: str = ROUTE_PRERENDERED_VIDEO,
) -> dict:
    if runtime not in RUNTIME_KINDS:
        raise ValueError(f"Unsupported effect runtime: {runtime}")
    if output_route not in OUTPUT_ROUTES:
        raise ValueError(f"Unsupported output route: {output_route}")
    return {
        "id": eid,
        "category": category,
        "name": name,
        "runtime": runtime,
        "output_route": output_route,
        "preview_source": preview_source,
        "preview": f"assets/preview-proxy/{eid}.mp4",
        "poster": f"assets/posters/{eid}.jpg",
        "duration": duration,
        "fps": fps,
        "description": description,
        "tags": tags or [],
        "engine": {
            "script": script,
            "adapter": adapter,
            "variant": variant,
            "schedule": schedule or [],
            "seed": seed,
            "render_duration": render_duration,
            "timeline_duration": timeline_duration,
            "segment": segment,
            "fade": fade,
            "native_size": native_size,
            "render_size": render_size,
            "output_match": output_match,
        },
    }


EFFECTS = [
    # 1. 块状吸附还原
    _e(
        "assemble-full-restore", "块状吸附还原", "块状逐级吸附还原版",
        r"块状吸附还原\块状逐级吸附还原版\character__A-full-restore__10s-1000k.mp4",
        "render_assemble_tweaks.py", "main_variant",
        duration=10.0, fps=30, variant="A-full-restore",
        output_match="A-full-restore",
        description="块面逐级错位、弧线回收，结尾完整回到原图，节奏更稳。",
        tags=["块状", "逐级吸附", "弧线回收"],
    ),
    _e(
        "orbit-glow-assemble", "块状吸附还原", "轨道光粒环绕汇聚版",
        r"块状吸附还原\轨道光粒环绕汇聚版\character__B-glow-orbit__10s-1000k.mp4",
        "render_assemble_tweaks.py", "main_variant",
        duration=10.0, fps=30, variant="B-glow-orbit",
        output_match="B-glow-orbit",
        description="块状归位时加入轨道光粒环绕，汇聚过程更有层次。",
        tags=["光粒", "轨道", "块状"],
    ),
    _e(
        "natural-restore-a", "块状吸附还原", "自然还原块状汇聚版",
        r"块状吸附还原\自然还原块状汇聚版\character__A-natural-restore__8s-1000k.mp4",
        "render_natural_restore_mirror.py", "main_variant",
        duration=8.0, fps=30, variant="A-natural-restore",
        output_match="A-natural-restore",
        description="块状散开后自然回收，末段用清晰原图交叉淡化，避免突然跳回。",
        tags=["自然还原", "交叉淡化", "块状"],
    ),
    _e(
        "natural-arc-landing-c", "块状吸附还原", "弧线落地还原版",
        r"块状吸附还原\弧线落地还原版\character__C-natural-arc-landing__8s-1000k.mp4",
        "render_natural_restore_mirror.py", "main_variant",
        duration=8.0, fps=30, variant="C-natural-arc-landing",
        output_match="C-natural-arc-landing",
        description="保留弧线位移和轻微残影，弧线与残影同步归零后清晰落地。",
        tags=["弧线", "落地", "自然还原"],
    ),

    # 2. 粒子弧线与花瓣碎片
    _e(
        "arc-pixel-assemble", "粒子弧线与花瓣碎片", "弧形像素汇聚版",
        r"粒子弧线与花瓣碎片\弧形像素汇聚版\particle-assemble__accepted.mp4",
        "render_wallpaper_particle.py", "particle_main",
        duration=8.0, fps=30, output_match="particle-assemble",
        description="像素色块沿弧线飞散、汇聚，形成颗粒感更强的重组过程。",
        tags=["像素", "弧线", "粒子"],
    ),
    _e(
        "radial-shatter-2x", "粒子弧线与花瓣碎片", "径向碎片扩散回收版",
        r"粒子弧线与花瓣碎片\径向碎片扩散回收版\character__2-radial-shatter__5s-2x-hevc-1100k.mp4",
        "render_six_wallpapers.py", "main_variant",
        duration=5.0, fps=30, variant="2-radial-shatter",
        render_duration=5.0, output_match="2-radial-shatter",
        description="中心径向碎片扩散后快速回收，采用已确认的 2 倍速五秒节奏。",
        tags=["径向碎片", "2倍速", "回收"],
    ),
    _e(
        "block-fluid-petal-8s", "粒子弧线与花瓣碎片", "块状流体花瓣-八秒慢版",
        r"粒子弧线与花瓣碎片\块状流体花瓣-八秒慢版\character__1-block-fluid-petal__8s-720p-900k-hevc.mp4",
        "render_multi_effect_ten_slow.py", "ten_schedule",
        duration=8.0, fps=30, schedule=["block", "fluid", "petal"], seed=1101,
        render_duration=8.0, timeline_duration=8.0, segment=8.0 / 3.0, fade=1.0,
        native_size=[1280, 720], render_size="native720",
        output_match="1-block-fluid-petal",
        description="块状、流体与花瓣三类动作在八秒内依次衔接，节奏放慢、过渡柔和。",
        tags=["块状", "流体", "花瓣", "慢版"],
    ),
    _e(
        "slow-drift-fast-back-b", "粒子弧线与花瓣碎片", "慢散快收周期B",
        r"粒子弧线与花瓣碎片\慢散快收周期B\cycle-B-slow-drift-fast-depth-back-hevc.mp4",
        "render_shatter_restore_cycle_v2.py", "main_variant",
        duration=7.5, fps=30, variant="B-slow-drift-fast-depth-back",
        output_match="B-slow-drift-fast-depth-back",
        description="缓慢景深漂流外散，随后快速风向回收，提前恢复清晰画面。",
        tags=["慢散快收", "景深", "风向"],
    ),

    # 3. 人物微动与视差漂移
    _e(
        "parallax-depth-c", "人物微动与视差漂移", "三层视差景深漂移版",
        r"人物微动与视差漂移\三层视差景深漂移版\微信图片_20241011190735_clear__C.mp4",
        "render_wallpapers.py", "parallax_c",
        duration=8.0, fps=30, output_match="__C.mp4",
        description="前中后三层轻微视差漂移，配合柔和粒子，适合人物和主体图片。",
        tags=["视差", "景深", "人物微动"],
    ),
    _e(
        "smooth-light-soft", "人物微动与视差漂移", "透明融合视差柔光-六秒版",
        r"人物微动与视差漂移\透明融合视差柔光-六秒版\character__012-smooth-light-soft__6s-720p-930k-hevc.mp4",
        "render_smooth_light_soft.py", "smooth_variant",
        duration=6.0, fps=30, variant="012-smooth-light-soft",
        native_size=[1280, 720], render_size="native720",
        output_match="012-smooth-light-soft",
        description="透明图层融合、轻微视差与柔光扫过，动作克制，不做夸张变形。",
        tags=["透明融合", "柔光", "视差"],
    ),

    # 4. 波浪流体与轻故障
    _e(
        "fluid-waves-dispersion", "波浪流体与轻故障", "流体波纹色散版",
        r"波浪流体与轻故障\流体波纹色散版\character__5-fluid-waves__10s-1000k.mp4",
        "render_six_wallpapers.py", "main_variant",
        duration=10.0, fps=30, variant="5-fluid-waves",
        output_match="5-fluid-waves",
        description="流体波纹推动画面，边缘加入轻微色散，主体区域保持稳定。",
        tags=["流体", "波纹", "色散"],
    ),
    _e(
        "breeze-glitch-fluid-8s", "波浪流体与轻故障", "微风故障流体-八秒慢版",
        r"波浪流体与轻故障\微风故障流体-八秒慢版\character__9-breeze-glitch-fluid-petal-mirror__8s-720p-900k-hevc.mp4",
        "render_multi_effect_ten_slow.py", "ten_schedule",
        duration=8.0, fps=30, schedule=["breeze", "glitch", "fluid", "petal", "mirror"], seed=1909,
        render_duration=8.0, timeline_duration=16.0, segment=3.2, fade=1.25,
        native_size=[1280, 720], render_size="native720",
        output_match="9-breeze-glitch-fluid-petal-mirror",
        description="微风、轻故障、流体、花瓣与镜像分段融合，八秒慢版，故障幅度克制。",
        tags=["微风", "轻故障", "流体", "花瓣"],
    ),

    # 5. 柔光雾霭散景
    _e(
        "rim-flake-bokeh-rise", "柔光雾霭散景", "暖雾轮廓散景上浮-八秒版",
        r"柔光雾霭散景\暖雾轮廓散景上浮-八秒版\character__03-rim-flake-bokeh-rise__8s-720p-900k-hevc.mp4",
        "render_rim_smooth_three.py", "rim_variant",
        duration=8.0, fps=30, variant="03-rim-flake-bokeh-rise",
        native_size=[1280, 720], render_size="native720",
        output_match="03-rim-flake-bokeh-rise",
        description="暖色轮廓光、雾霭和上浮散景，末段缓慢消散，不硬切回原图。",
        tags=["暖雾", "轮廓光", "散景"],
    ),
    _e(
        "mist-galaxy-02", "柔光雾霭散景", "星河流萤极光-八秒版",
        r"柔光雾霭散景\星河流萤极光-八秒版\character__mist-02-galaxy-firefly-river__8s-720p-hq-hevc.mp4",
        "render_mist_five_fusion.py", "mist_only",
        duration=8.0, fps=30, variant="02-galaxy-firefly-river",
        native_size=[1280, 720], render_size="native720",
        output_match="mist-02",
        description="星河、流萤与极光色雾融合，低频柔光运动，适合夜间和人物壁纸。",
        tags=["星河", "流萤", "极光", "雾霭"],
    ),
    _e(
        "bokeh-soft-mist-60", "柔光雾霭散景", "柔雾散景低幅柔光-八秒版",
        r"柔光雾霭散景\柔雾散景低幅柔光-八秒60帧版\character__bokeh-soft-mist__8s-720p60-hevc.mp4",
        "render_coordinated_six.py", "coordinated_only",
        duration=8.0, fps=60, variant="bokeh-soft-mist",
        native_size=[1280, 720], render_size="native720",
        output_match="bokeh-soft-mist",
        description="低幅度柔雾与散景同深漂移，运动更顺滑。",
        tags=["柔雾", "散景", "低幅"],
    ),
    _e(
        "mist-water-04", "柔光雾霭散景", "琉璃水镜涟漪-八秒版",
        r"柔光雾霭散景\琉璃水镜涟漪-八秒版\character__mist-04-glass-water-mirror-moon__8s-720p-hq-hevc.mp4",
        "render_mist_five_fusion.py", "mist_only",
        duration=8.0, fps=30, variant="04-glass-water-mirror-moon",
        native_size=[1280, 720], render_size="native720",
        output_match="mist-04",
        description="琉璃质感水镜、涟漪和月光反射，柔光缓慢流动。",
        tags=["水镜", "涟漪", "月光", "琉璃"],
    ),
    _e(
        "mist-neon-05", "柔光雾霭散景", "霓虹流光散景-八秒版",
        r"柔光雾霭散景\霓虹流光散景-八秒版\character__mist-05-neon-night-light-wings__8s-720p-hq-hevc.mp4",
        "render_mist_five_fusion.py", "mist_only",
        duration=8.0, fps=30, variant="05-neon-night-light-wings",
        native_size=[1280, 720], render_size="native720",
        output_match="mist-05",
        description="霓虹色流光与散景翅膀光效，边缘光感更强但主体保持清晰。",
        tags=["霓虹", "流光", "散景"],
    ),

    # 6. 多效串联综合融合
    _e(
        "orbit-block-sweep-60", "多效串联综合融合", "轨道块影环绕扫光-八秒版",
        r"多效串联综合融合\轨道块影环绕扫光-八秒60帧版\character__orbit-block-sweep__8s-720p60-hevc.mp4",
        "render_orbit_block_sweep_8s60.py", "orbit_only",
        duration=8.0, fps=60, variant="orbit-block-sweep",
        native_size=[1280, 720], render_size="native720",
        output_match="orbit-block-sweep",
        description="轨道块影环绕与层次扫光同步运动，连贯且有速度感。",
        tags=["轨道", "块影", "扫光"],
    ),
    _e(
        "mirror-block-wisp-16s", "多效串联综合融合", "镜像块状游丝环绕扫光-十六秒版",
        r"多效串联综合融合\镜像块状游丝环绕扫光-十六秒版\character__10-mirror-block-wisp-orbit-sweep__16s-720p-900k-hevc.mp4",
        "render_multi_effect_ten_slow.py", "ten_schedule",
        duration=16.0, fps=30, schedule=["mirror", "block", "wisp", "orbit", "sweep"], seed=2010,
        render_duration=16.0, timeline_duration=16.0, segment=3.2, fade=1.25,
        native_size=[1280, 720], render_size="native720",
        output_match="10-mirror-block-wisp-orbit-sweep",
        description="镜像、块状、游丝、轨道和扫光五段融合，十六秒完整串联。",
        tags=["镜像", "游丝", "轨道", "扫光", "长版"],
    ),
    _e(
        "wisp-block-tail-60", "多效串联综合融合", "块面拖尾游丝光尾-八秒版",
        r"多效串联综合融合\块面拖尾游丝光尾-八秒60帧版\character__wisp-block-tail__8s-720p60-hevc.mp4",
        "render_coordinated_six.py", "coordinated_only",
        duration=8.0, fps=60, variant="wisp-block-tail",
        native_size=[1280, 720], render_size="native720",
        output_match="wisp-block-tail",
        description="块面拖尾与游丝光尾同向运动，轨迹更连续。",
        tags=["块面拖尾", "游丝", "光尾"],
    ),
    _e(
        "combined-grand", "多效串联综合融合", "三效合并幅度三版",
        r"多效串联综合融合\三效合并幅度三版\character__5-combined-grand-wave__10s-hevc.mp4",
        "render_combined.py", "combined_grand",
        duration=10.0, fps=30, variant="grand",
        output_match="combined-grand",
        description="波浪、色散、雾光、粒子和扫光的大幅度合并版本，视觉层次最丰富。",
        tags=["综合融合", "大幅度", "粒子", "扫光"],
    ),
    _e(
        "ab-sequential-chain", "多效串联综合融合", "AB块状光粒顺序串联版",
        r"多效串联综合融合\AB块状光粒顺序串联版\character__AB-sequential-chain__12s-hevc.mp4",
        "render_ab_sequential_chain.py", "ab_chain",
        duration=12.0, fps=30, output_match="AB-sequential-chain",
        description="A 块状消散归位结束后，B 光粒与块状效果再接续，不是简单拼接。",
        tags=["AB串联", "顺序动画", "块状", "光粒"],
    ),

    # 7. 推荐特效
    _e(
        "head-wave-motion", "推荐特效", "人物微动加强三版",
        r"推荐特效\人物微动加强三版\character__5-motion-drift-head-wave-1000k__10s-hevc.mp4",
        "render_head_1000k.py", "head_render",
        duration=10.0, fps=30, output_match="motion-drift-head-wave",
        description="头部与身体低幅 wave、背景流体和轻微色散，人物主体保持可见。",
        tags=["人物微动", "头部wave", "流体"],
    ),
    _e(
        "mist-dawn-03", "推荐特效", "晨光金瓣花瓣-八秒版",
        r"推荐特效\晨光金瓣花瓣-八秒版\character__mist-03-warm-dawn-golden-petals__8s-720p-hq-hevc.mp4",
        "render_mist_five_fusion.py", "mist_only",
        duration=8.0, fps=30, variant="03-warm-dawn-golden-petals",
        native_size=[1280, 720], render_size="native720",
        output_match="mist-03",
        description="晨光、金色花瓣与暖色雾霭融合，氛围明亮柔和。",
        tags=["晨光", "金瓣", "花瓣", "雾霭"],
    ),
    _e(
        "wisp-arc-ribbon-60", "推荐特效", "游丝弧带层次扫光-八秒版",
        r"推荐特效\游丝弧带层次扫光-八秒60帧版\character__wisp-arc-ribbon__8s-720p60-hevc.mp4",
        "render_coordinated_six.py", "coordinated_only",
        duration=8.0, fps=60, variant="wisp-arc-ribbon",
        native_size=[1280, 720], render_size="native720",
        output_match="wisp-arc-ribbon",
        description="弧带游丝分层运动，配合扫光和块面，顺滑呈现。",
        tags=["游丝", "弧带", "层次扫光"],
    ),
]

EFFECTS_BY_ID = {item["id"]: item for item in EFFECTS}

RESOLUTIONS = {
    "1080p": {
        "width": 1920, "height": 1080, "bitrate_kbps": 1600, "floor_kbps": 1350,
        "aspect_ratio": "16:9",
    },
    "720p": {
        "width": 1280, "height": 720, "bitrate_kbps": 1100, "floor_kbps": 1000,
        "aspect_ratio": "16:9",
    },
    "1080p_4x3": {
        "width": 1440, "height": 1080, "bitrate_kbps": 1600, "floor_kbps": 1350,
        "aspect_ratio": "4:3",
    },
    "720p_4x3": {
        "width": 960, "height": 720, "bitrate_kbps": 1100, "floor_kbps": 1000,
        "aspect_ratio": "4:3",
    },
}

RESOLUTION_ORDER = ("1080p", "720p", "1080p_4x3", "720p_4x3")


def resolution_label(key: str | None) -> str:
    """返回界面和报告使用的紧凑规格名；内部 key 仍保持稳定。"""
    value = str(key or "").strip()
    spec = RESOLUTIONS.get(value)
    if spec is None:
        return value or "--"
    aspect = str(spec.get("aspect_ratio") or "16:9")
    if aspect == "16:9":
        return value
    base = value.split("_", 1)[0]
    return f"{base} · {aspect}"


def categories_with_effects() -> list[dict]:
    result = []
    for category in CATEGORIES:
        items = [deepcopy(e) for e in EFFECTS if e["category"] == category]
        result.append({"name": category, "effects": items, "count": len(items)})
    return result


def get_effect(effect_id: str) -> dict:
    return deepcopy(EFFECTS_BY_ID[effect_id])
