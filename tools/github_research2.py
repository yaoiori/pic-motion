import json, urllib.request
for r in ['ScreenPlayDev/screenplay','ScreenPlayDev/ScreenPlay','rocksdanister/lively','lively-community/lively','microsoft/WindowsAppSDK','microsoft/WinUI','microsoft/WebView2','microsoft/winget-pkgs','getsentry/sentry-python','python-visualization/folium']:
    try:
        req=urllib.request.Request('https://api.github.com/repos/'+r, headers={'User-Agent':'research','Accept':'application/vnd.github+json'})
        with urllib.request.urlopen(req, timeout=20) as resp: d=json.load(resp)
        lic=(d.get('license') or {}).get('spdx_id') if d.get('license') else '-'
        print(f"{d['full_name']}|stars={d['stargazers_count']}|license={lic}|pushed={d['pushed_at'][:10]}|lang={d.get('language')}|{(d.get('description') or '')[:120]}")
    except Exception as e: print(f"{r}|ERROR={e}")
