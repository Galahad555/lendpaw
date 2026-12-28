# Builds dist/Lendpaw-X.Y.Z.zip: the app, the reader and its own Python. Needs Python 3.12 and the .NET SDK.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$version = (Get-Content app/VERSION -Raw).Trim()
$pyVersion = '3.12.10'
$pySha256 = '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3'
function Check { if ($LASTEXITCODE) { throw "The last command failed ($LASTEXITCODE)" } }

dotnet build reader -c Release -o build/reader; Check
$reader = 'app/modules/mercadolibre/reader'
New-Item -ItemType Directory -Force $reader, dist, build/python | Out-Null
Copy-Item build/reader/MLReader.exe, build/reader/MLReader.exe.config, build/reader/Microsoft.Web.WebView2.Core.dll, build/reader/Microsoft.Web.WebView2.WinForms.dll, build/reader/runtimes/win-x64/native/WebView2Loader.dll $reader

$zip = "build/python-$pyVersion.zip"
if (-not (Test-Path $zip)) { Invoke-WebRequest "https://www.python.org/ftp/python/$pyVersion/python-$pyVersion-embed-amd64.zip" -OutFile $zip -UseBasicParsing }
$got = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
if ($got -ne $pySha256) { throw "Unexpected Python download: $got" }

$out = "build/Lendpaw"
if (Test-Path $out) { Remove-Item $out -Recurse -Force }
New-Item -ItemType Directory $out | Out-Null
Expand-Archive $zip "$out/python"
Set-Content "$out/python/python312._pth" "python312.zip`r`n.`r`nLib\site-packages" -Encoding ascii
python -m pip install --quiet --only-binary=:all: --python-version 3.12 --platform win_amd64 --no-deps --target "$out/python/Lib/site-packages" -r requirements.txt; Check
Remove-Item "$out/python/Lib/site-packages/bin" -Recurse -Force -ErrorAction SilentlyContinue
Copy-Item app $out -Recurse
Copy-Item install.py, Install.bat, Uninstall.bat, LICENSE, THIRD_PARTY.md $out
Get-ChildItem $out -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
python -c "import shutil,sys;shutil.make_archive(sys.argv[1],'zip','build','Lendpaw')" "dist/Lendpaw-$version"; Check
Get-Item "dist/Lendpaw-$version.zip" | Select-Object Name, Length
