; Wallpaper Motion Studio v0.53 Inno Setup script
; Unsigned direct build: iscc /DUnsignedInstaller installer.iss
; Signed build: powershell -File .\build_exe.ps1 -Sign -CreateLocalDevCert

#define AppName "Wallpaper Motion Studio"
#define AppVersion "0.53"
#define AppPublisher "yaoiori"
#define AppURL "https://github.com/yaoiori"
#define AppRepoURL "https://github.com/yaoiori/pic-motion"
#define AppIssuesURL "https://github.com/yaoiori/pic-motion/issues/new/choose"
#define AppReleasesURL "https://github.com/yaoiori/pic-motion/releases"
#define AppEmail "77308456@qq.com"

[Setup]
AppId={{8F3C2A91-6D47-4E2B-9A7F-2C6D8E1A0200}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} v{#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppIssuesURL}
AppUpdatesURL={#AppReleasesURL}
AppComments=本地静态图片一键生成动态壁纸
VersionInfoVersion=0.53.0.0
VersionInfoProductVersion=0.53.0.0
VersionInfoCompany=yaoiori
VersionInfoDescription=Wallpaper Motion Studio Setup
VersionInfoProductName=Wallpaper Motion Studio
VersionInfoCopyright=Copyright (C) 2026 yaoiori
DefaultDirName={localappdata}\Programs\WallpaperMotionStudio
DefaultGroupName=Wallpaper Motion Studio
DisableProgramGroupPage=yes
OutputDir=installer-output
OutputBaseFilename=WallpaperMotionStudio-Setup-0.53
SetupIconFile=assets\app-icon.ico
UninstallDisplayIcon={app}\WallpaperMotionStudio.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ShowLanguageDialog=yes
LanguageDetectionMethod=none

#ifndef SignedInstaller
  #define UnsignedInstaller
#endif
#ifndef UnsignedInstaller
SignTool=wms
SignedUninstaller=yes
#endif

[Languages]
Name: "chinesesimplified"; MessagesFile: "installer-languages\ChineseSimplified.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加图标："; Flags: checkedonce

[Files]
Source: "dist\WallpaperMotionStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Wallpaper Motion Studio"; Filename: "{app}\WallpaperMotionStudio.exe"; WorkingDir: "{app}"
Name: "{group}\使用说明"; Filename: "{app}\使用说明.txt"; WorkingDir: "{app}"
Name: "{group}\卸载 Wallpaper Motion Studio"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Wallpaper Motion Studio"; Filename: "{app}\WallpaperMotionStudio.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[UninstallDelete]
; 安全软件或索引器短暂占用大体积运行库时，标准卸载可能留下空目录或 ffmpeg.exe；这里做一次兜底清理。
; 用户作品、设置和日志位于 %LOCALAPPDATA%\WallpaperMotionStudio，不在 {app} 内。
Type: filesandordirs; Name: "{app}\_internal"
Type: dirifempty; Name: "{app}"

[Run]
Filename: "{app}\WallpaperMotionStudio.exe"; Description: "立即启动 Wallpaper Motion Studio"; Flags: nowait postinstall skipifsilent
