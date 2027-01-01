import json, urllib.request
repos = [
'rocksdanister/lively','ScreenPlayDev/ScreenPlay','electron/electron','tauri-apps/tauri',
'pyside/pyside-setup','microsoft/winget-cli','velopack/velopack','jrsoftware/issrc',
'electron-userland/electron-builder','getsentry/sentry-native','google/breakpad',
'zhiyiYo/PyQt-Fluent-Widgets','spyder-ide/qtawesome','mpv-player/mpv','moderngl/moderngl',
'ffmpeg/ffmpeg','opencv/opencv','GStreamer/gstreamer','remotion-dev/remotion','motion-canvas/motion-canvas',
'pyinstaller/pyinstaller','python/cpython'
]
for r in repos:
    try:
        req=urllib.request.Request('https://api.github.com/repos/'+r, headers={'User-Agent':'wallpaper-studio-research','Accept':'application/vnd.github+json'})
        with urllib.request.urlopen(req, timeout=20) as resp:
            d=json.load(resp)
        lic=(d.get('license') or {}).get('spdx_id') if d.get('license') else '-'
        print(f"{d['full_name']}|stars={d['stargazers_count']}|license={lic}|pushed={d['pushed_at'][:10]}|archived={d['archived']}|{d.get('language')}|{(d.get('description') or '')[:100]}")
    except Exception as e:
        print(f"{r}|ERROR={type(e).__name__}: {e}")
