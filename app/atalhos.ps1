param([Parameter(Mandatory=$true)][string]$App, [switch]$Remove)
$AppId = 'Ramater.BaixadorYouTube'   # o mesmo ID que o app.py usa na janela
$ws  = New-Object -ComObject WScript.Shell
$pyw = Join-Path $App 'venv\Scripts\pythonw.exe'
$srv = Join-Path $App 'server.py'
$gui = Join-Path $App 'app.py'
$ico = Join-Path $App 'icon.ico'
$desk  = [Environment]::GetFolderPath('Desktop')
$progs = [Environment]::GetFolderPath('Programs')
$start = [Environment]::GetFolderPath('Startup')
$items = @(
  @{ Path = Join-Path $desk  'Baixador YouTube.lnk';             Target = $pyw; Args = "`"$gui`"";               Id = $true },
  @{ Path = Join-Path $progs 'Baixador YouTube.lnk';             Target = $pyw; Args = "`"$gui`"";               Id = $true },
  @{ Path = Join-Path $start 'Baixador YouTube (servidor).lnk';  Target = $pyw; Args = "`"$srv`" --no-browser"; Id = $false },
  @{ Path = Join-Path $progs 'Desinstalar Baixador YouTube.lnk'; Target = (Join-Path $App 'Desinstalar.bat'); Args = ''; Id = $false }
)

# Grava o AppUserModelID no atalho: assim a janela do Baixador fica ligada a ele
# na barra de tarefas (nome e ícone do Baixador, não do Python), inclusive ao fixar.
$code = @"
using System;
using System.Runtime.InteropServices;
[ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IPropertyStore {
  void GetCount(out uint c);
  void GetAt(uint i, out PKey k);
  void GetValue(ref PKey k, out PVar v);
  void SetValue(ref PKey k, ref PVar v);
  void Commit();
}
[StructLayout(LayoutKind.Sequential, Pack = 4)]
struct PKey { public Guid fmtid; public uint pid; }
[StructLayout(LayoutKind.Explicit)]
struct PVar { [FieldOffset(0)] public ushort vt; [FieldOffset(8)] public IntPtr p; [FieldOffset(8)] public long pad; }
public static class BaixadorLnk {
  [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
  static extern void SHGetPropertyStoreFromParsingName(string path, IntPtr bc, int flags, ref Guid iid,
    [MarshalAs(UnmanagedType.Interface)] out IPropertyStore ps);
  public static void SetAppId(string path, string appId) {
    Guid iid = new Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99");
    IPropertyStore ps;
    SHGetPropertyStoreFromParsingName(path, IntPtr.Zero, 2, ref iid, out ps);  // GPS_READWRITE
    PKey key = new PKey { fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), pid = 5 };  // System.AppUserModel.ID
    PVar v = new PVar { vt = 31, p = Marshal.StringToCoTaskMemUni(appId) };  // VT_LPWSTR
    try { ps.SetValue(ref key, ref v); ps.Commit(); }
    finally { Marshal.FreeCoTaskMem(v.p); Marshal.ReleaseComObject(ps); }
  }
}
"@
$canSetId = $true
try { Add-Type -TypeDefinition $code -ErrorAction Stop } catch { $canSetId = $false }

foreach ($i in $items) {
  if ($Remove) { Remove-Item -LiteralPath $i.Path -ErrorAction SilentlyContinue; continue }
  $l = $ws.CreateShortcut($i.Path)
  $l.TargetPath = $i.Target
  $l.Arguments = $i.Args
  $l.WorkingDirectory = $App
  $l.IconLocation = "$ico,0"
  $l.Description = 'Baixador - video, audio e imagem'
  $l.Save()
  if ($i.Id -and $canSetId) {
    try { [BaixadorLnk]::SetAppId($i.Path, $AppId) } catch { }
  }
}
