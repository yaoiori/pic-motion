param(
    [Parameter(Mandatory = $true)]
    [string]$Folder,

    [uint32]$TickMs = 10000,
    [uint32]$Shuffle = 1,

    # Windows DESKTOP_WALLPAPER_POSITION: DWPOS_FILL = 4
    [int]$Position = 4
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $Folder -PathType Container)) {
    throw "Slideshow folder not found: $Folder"
}

$code = @'
using System;
using System.Runtime.InteropServices;

namespace WallpaperMotion
{
    [StructLayout(LayoutKind.Sequential)]
    public struct RECT
    {
        public int Left;
        public int Top;
        public int Right;
        public int Bottom;
    }

    [ComImport]
    [Guid("B92B56A9-8B55-4E14-9A89-0199BBB6F93B")]
    [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IDesktopWallpaper
    {
        int SetWallpaper([MarshalAs(UnmanagedType.LPWStr)] string monitorId, [MarshalAs(UnmanagedType.LPWStr)] string wallpaper);
        int GetWallpaper([MarshalAs(UnmanagedType.LPWStr)] string monitorId, out IntPtr wallpaper);
        int GetMonitorDevicePathAt(uint monitorIndex, out IntPtr monitorId);
        int GetMonitorDevicePathCount(out uint count);
        int GetMonitorRECT([MarshalAs(UnmanagedType.LPWStr)] string monitorId, out RECT rect);
        int SetBackgroundColor(uint color);
        int GetBackgroundColor(out uint color);
        int SetPosition(int position);
        int GetPosition(out int position);
        int SetSlideshow(IntPtr items);
        int GetSlideshow(out IntPtr items);
        int SetSlideshowOptions(uint options, uint slideshowTick);
        int GetSlideshowOptions(out uint options, out uint slideshowTick);
        int AdvanceSlideshow([MarshalAs(UnmanagedType.LPWStr)] string monitorId, int direction);
        int GetStatus(out uint state);
        int Enable(bool enable);
    }

    [ComImport]
    [Guid("C2CF3110-460E-4FC1-B9D0-8A1C0C9CC4BD")]
    public class DesktopWallpaper { }

    internal static class Native
    {
        [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
        public static extern int SHCreateItemFromParsingName(string path, IntPtr pbc, ref Guid riid, out IntPtr item);

        [DllImport("shell32.dll")]
        public static extern int SHCreateShellItemArrayFromShellItem(IntPtr item, ref Guid riid, out IntPtr array);
    }

    public static class SlideshowApplicator
    {
        public static void Apply(string folder, uint tickMs, uint shuffle, int position)
        {
            Guid iidShellItem = new Guid("43826D1E-E718-42EE-BC55-A1E261C37BFE");
            Guid iidShellArray = new Guid("B63EA76D-1F85-456F-A19C-48159EFA858B");
            IntPtr shellItem = IntPtr.Zero;
            IntPtr shellArray = IntPtr.Zero;

            try
            {
                int hr = Native.SHCreateItemFromParsingName(folder, IntPtr.Zero, ref iidShellItem, out shellItem);
                if (hr != 0)
                {
                    throw new COMException("SHCreateItemFromParsingName failed", hr);
                }

                hr = Native.SHCreateShellItemArrayFromShellItem(shellItem, ref iidShellArray, out shellArray);
                if (hr != 0)
                {
                    throw new COMException("SHCreateShellItemArrayFromShellItem failed", hr);
                }

                var wallpaper = (IDesktopWallpaper)new DesktopWallpaper();
                hr = wallpaper.SetSlideshowOptions(shuffle, tickMs);
                if (hr != 0)
                {
                    throw new COMException("SetSlideshowOptions failed", hr);
                }

                hr = wallpaper.SetPosition(position);
                if (hr != 0)
                {
                    throw new COMException("SetPosition failed", hr);
                }

                hr = wallpaper.SetSlideshow(shellArray);
                if (hr != 0)
                {
                    throw new COMException("SetSlideshow failed", hr);
                }
            }
            finally
            {
                if (shellArray != IntPtr.Zero)
                {
                    Marshal.Release(shellArray);
                }
                if (shellItem != IntPtr.Zero)
                {
                    Marshal.Release(shellItem);
                }
            }
        }
    }
}
'@

if (-not ("WallpaperMotion.SlideshowApplicator" -as [type])) {
    Add-Type -TypeDefinition $code -Language CSharp
}

[WallpaperMotion.SlideshowApplicator]::Apply($Folder, $TickMs, $Shuffle, $Position)
Write-Output "OK slideshow applied: $Folder"
