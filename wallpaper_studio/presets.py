"""已确认保留的壁纸动效预设。"""

PRESETS = [
    {
        "id": "particle-arc-assemble",
        "name": "弧形像素汇聚",
        "engine": "particle_assemble.py",
        "kind": "particle",
        "variant": None,
        "duration": 8.0,
        "description": "色块从画面四周沿弧线飞入，扫描汇聚成壁纸，带轻微辉光与残影。",
    },
    {
        "id": "block-assemble-b",
        "name": "慢速收尾还原 B",
        "engine": "block_restore.py",
        "kind": "variant",
        "variant": "B-clear-tail-settle",
        "duration": 10.0,
        "description": "后半段回收更慢，结尾留出清晰稳定段，降低突然跳回感。",
    },
    {
        "id": "full-restore-a",
        "name": "完整还原汇聚 A",
        "engine": "assemble_tweaks.py",
        "kind": "variant",
        "variant": "A-full-restore",
        "duration": 10.0,
        "description": "块状碎片逐级吸附，首尾完整还原原图，弧形回收。",
    },
    {
        "id": "glow-orbit-b",
        "name": "轨道光粒汇聚 B",
        "engine": "assemble_tweaks.py",
        "kind": "variant",
        "variant": "B-glow-orbit",
        "duration": 10.0,
        "description": "块状汇聚叠加低透明度轨道光粒，结尾干净还原。",
    },
    {
        "id": "slow-out-fast-back-b",
        "name": "慢散快收景深周期 B",
        "engine": "cycle_slow_fast.py",
        "kind": "cycle",
        "variant": "B-slow-drift-fast-depth-back",
        "duration": 7.5,
        "description": "开头缓慢碎裂漂流，峰值缩短，回流加速并提前恢复清晰度，末段自然交叉还原。",
    },
]


def get_preset(preset_id: str) -> dict:
    for preset in PRESETS:
        if preset["id"] == preset_id:
            return preset
    raise KeyError(f"未知效果预设：{preset_id}")
