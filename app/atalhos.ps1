param([Parameter(Mandatory=$true)][string]$App, [switch]$Remove)
$ws  = New-Object -ComObject WScript.Shell
$pyw = Join-Path $App 'venv\Scripts\pythonw.exe'
$srv = Join-Path $App 'server.py'
$gui = Join-Path $App 'app.py'
$ico = Join-Path $App 'icon.ico'
$desk  = [Environment]::GetFolderPath('Desktop')
$progs = [Environment]::GetFolderPath('Programs')
$start = [Environment]::GetFolderPath('Startup')
$items = @(
  @{ Path = Join-Path $desk  'Baixador YouTube.lnk';            Target = $pyw; Args = "`"$gui`"" },
  @{ Path = Join-Path $progs 'Baixador YouTube.lnk';            Target = $pyw; Args = "`"$gui`"" },
  @{ Path = Join-Path $start 'Baixador YouTube (servidor).lnk'; Target = $pyw; Args = "`"$srv`" --no-browser" },
  @{ Path = Join-Path $progs 'Desinstalar Baixador YouTube.lnk'; Target = (Join-Path $App 'Desinstalar.bat'); Args = '' }
)
foreach ($i in $items) {
  if ($Remove) { Remove-Item -LiteralPath $i.Path -ErrorAction SilentlyContinue; continue }
  $l = $ws.CreateShortcut($i.Path)
  $l.TargetPath = $i.Target
  $l.Arguments = $i.Args
  $l.WorkingDirectory = $App
  $l.IconLocation = $ico
  $l.Description = 'Baixador YouTube - MP4 e MP3'
  $l.Save()
}
