from __future__ import annotations

import ast
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREVIEW = ROOT / "assets" / "preview-source"
SCRIPTS = ROOT / "legacy_scripts"
FFPROBE = ROOT / "bin" / "ffprobe.exe"
OUT_JSON = ROOT / "assets" / "inventory.json"
OUT_MD = ROOT / "assets" / "inventory-summary.md"


def probe(path: Path) -> dict:
    cmd = [
        str(FFPROBE), "-v", "error",
        "-select_streams", "v:0",
        "-show_entries",
        "stream=codec_name,width,height,r_frame_rate,avg_frame_rate,nb_frames,bit_rate:format=duration,bit_rate,size",
        "-of", "json", str(path),
    ]
    try:
        data = json.loads(subprocess.check_output(cmd, text=True, encoding="utf-8", errors="replace"))
        stream = (data.get("streams") or [{}])[0]
        fmt = data.get("format", {})
        return {
            "codec": stream.get("codec_name"),
            "width": stream.get("width"),
            "height": stream.get("height"),
            "fps": stream.get("avg_frame_rate") or stream.get("r_frame_rate"),
            "frames": stream.get("nb_frames"),
            "video_bit_rate": stream.get("bit_rate"),
            "duration": fmt.get("duration"),
            "format_bit_rate": fmt.get("bit_rate"),
            "size": fmt.get("size"),
        }
    except Exception as exc:
        return {"error": repr(exc)}


def literal_or_src(node: ast.AST, source: str) -> str:
    try:
        value = ast.literal_eval(node)
        if isinstance(value, (str, int, float, bool, list, tuple, dict, type(None))):
            text = repr(value)
            return text[:500]
    except Exception:
        pass
    return ast.get_source_segment(source, node) or type(node).__name__


def analyze_script(path: Path) -> dict:
    source = path.read_text(encoding="utf-8", errors="replace")
    tree = ast.parse(source, filename=str(path))
    imports: list[str] = []
    constants: dict[str, str] = {}
    functions: list[str] = []
    classes: list[str] = []
    args: list[str] = []
    interesting_strings: list[str] = []

    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imports.append(ast.get_source_segment(source, node) or "")
        elif isinstance(node, ast.FunctionDef):
            functions.append(node.name)
        elif isinstance(node, ast.ClassDef):
            classes.append(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id.isupper():
                    constants[target.id] = literal_or_src(node.value, source)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id.isupper():
            constants[node.target.id] = literal_or_src(node.value, source)

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = ast.unparse(node.func) if hasattr(ast, "unparse") else ""
            if "add_argument" in func:
                args.append(ast.get_source_segment(source, node) or "")
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            s = node.value
            if any(k in s for k in ("character__", ".mp4", "D:\\", "J:\\", "E:\\", "OUT", "INPUT", "SRC", "PATH", "FRAMES", "VARIANT")):
                if len(s) <= 500:
                    interesting_strings.append(s)

    # de-duplicate while preserving order
    def uniq(items):
        seen = set()
        out = []
        for item in items:
            if item not in seen:
                seen.add(item)
                out.append(item)
        return out

    return {
        "file": path.name,
        "lines": len(source.splitlines()),
        "imports": uniq(imports),
        "constants": constants,
        "functions": functions,
        "classes": classes,
        "args": uniq(args),
        "interesting_strings": uniq(interesting_strings)[:80],
    }


def main() -> None:
    previews = []
    for path in sorted(PREVIEW.rglob("*.mp4")):
        rel = path.relative_to(PREVIEW)
        parts = rel.parts
        previews.append({
            "category": parts[0] if len(parts) > 1 else "",
            "effect_folder": parts[1] if len(parts) > 2 else path.stem,
            "file": path.name,
            "relative_path": str(rel),
            "size_bytes": path.stat().st_size,
            "probe": probe(path),
        })

    scripts = [analyze_script(path) for path in sorted(SCRIPTS.glob("*.py"))]
    inventory = {"preview_count": len(previews), "script_count": len(scripts), "previews": previews, "scripts": scripts}
    OUT_JSON.write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [f"# 效果与脚本盘点\n\n预览 {len(previews)} 个；脚本 {len(scripts)} 个。\n", "## 预览\n"]
    current = None
    for item in previews:
        if item["category"] != current:
            current = item["category"]
            lines.append(f"\n### {current}\n")
        p = item["probe"]
        lines.append(
            f"- {item['effect_folder']} / `{item['file']}` — "
            f"{p.get('codec')} {p.get('width')}×{p.get('height')} {p.get('fps')} fps "
            f"{float(p.get('duration') or 0):.1f}s {int(p.get('video_bit_rate') or 0)/1000:.0f}k"
        )
    lines.append("\n## 脚本\n")
    for s in scripts:
        lines.append(f"\n### {s['file']} ({s['lines']} 行)")
        if s["constants"]:
            lines.append("常量：")
            for k, v in list(s["constants"].items())[:20]:
                lines.append(f"- `{k} = {v}`")
        if s["args"]:
            lines.append("参数：")
            for a in s["args"][:12]:
                lines.append(f"- `{a}`")
        if s["functions"]:
            lines.append("函数：" + ", ".join(s["functions"][:40]))
        if s["interesting_strings"]:
            lines.append("关键字符串：")
            for x in s["interesting_strings"][:25]:
                lines.append(f"- `{x}`")
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"preview_count": len(previews), "script_count": len(scripts), "json": str(OUT_JSON), "md": str(OUT_MD)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
