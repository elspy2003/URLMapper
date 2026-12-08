param(
    [Parameter(Mandatory = $true)][int]$ProcessId,
    [Parameter(Mandatory = $true)][string]$OutPath
)

Add-Type -AssemblyName System.Drawing
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
using System.Drawing;

public class WinCapture {
    [StructLayout(LayoutKind.Sequential)]
    public struct RECT { public int Left; public int Top; public int Right; public int Bottom; }

    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hWnd, IntPtr hdcBlt, uint flags);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);

    public static bool Capture(IntPtr hWnd, string path) {
        RECT rect;
        if (!GetWindowRect(hWnd, out rect)) return false;
        int width = Math.Max(rect.Right - rect.Left, 1);
        int height = Math.Max(rect.Bottom - rect.Top, 1);
        using (Bitmap bitmap = new Bitmap(width, height)) {
            using (Graphics graphics = Graphics.FromImage(bitmap)) {
                IntPtr hdc = graphics.GetHdc();
                bool ok = PrintWindow(hWnd, hdc, 2);
                graphics.ReleaseHdc(hdc);
                if (!ok) return false;
            }
            bitmap.Save(path, System.Drawing.Imaging.ImageFormat.Png);
        }
        return true;
    }
}
"@ -ReferencedAssemblies System.Drawing

$process = Get-Process -Id $ProcessId -ErrorAction Stop
$handle = $process.MainWindowHandle
if ($handle -eq [IntPtr]::Zero) {
    Write-Error "window not ready"
    exit 1
}
[WinCapture]::SetForegroundWindow($handle) | Out-Null
Start-Sleep -Milliseconds 700
if (-not [WinCapture]::Capture($handle, $OutPath)) {
    Write-Error "PrintWindow failed"
    exit 2
}
Write-Output "saved $OutPath"
