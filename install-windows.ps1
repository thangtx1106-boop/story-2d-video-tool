# Cài máy phụ trên Windows để cùng VPS làm video. Mở PowerShell (không cần quyền quản trị), dán:
#   irm https://raw.githubusercontent.com/thangtx1106-boop/story-2d-video-tool/claude/project-thread-xqaawd/install-windows.ps1 | iex
# Chạy lại lệnh này để cài lại hoặc ghép lại. Mọi thứ nằm trong một thư mục, gỡ bằng cách xoá thư mục đó và hai lối tắt.
# Biến môi trường để thử: MAY_BRANCH (nhánh), MAY_DIR (thư mục cài), MAY_THU=1 (cài rồi đo tốc độ, không ghép, không tạo lối tắt).

function KhongDau($t) {   # phông chữ mặc định của cửa sổ PowerShell không vẽ được nhiều chữ có dấu
    $t = "$t".Replace([string][char]0x111, 'd').Replace([string][char]0x110, 'D').Normalize([Text.NormalizationForm]::FormD)
    [regex]::Replace($t, '\p{Mn}', '')
}

function Install-MayPhu {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'   # thanh tiến độ làm PowerShell 5 tải chậm đi nhiều lần
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
    $repo = 'thangtx1106-boop/story-2d-video-tool'
    $branch = if ($env:MAY_BRANCH) { $env:MAY_BRANCH } else { 'claude/project-thread-xqaawd' }
    # Mọi thứ (công cụ, giọng đọc, kho ảnh, file tạm) nằm trong một thư mục, trên ổ còn trống nhiều nhất
    $o = Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | Sort-Object FreeSpace -Descending | Select-Object -First 1
    $dir = if ($o.DeviceID -eq $env:SystemDrive) { Join-Path $env:LOCALAPPDATA 'story-video' } else { "$($o.DeviceID)\story-video" }
    foreach ($d in @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | ForEach-Object { "$($_.DeviceID)\story-video" }) + (Join-Path $env:LOCALAPPDATA 'story-video')) {
        if (Test-Path "$d\may.json") { $dir = $d }   # đã cài từ trước thì cài lại đúng chỗ đó
    }
    if ($env:MAY_DIR) { $dir = $env:MAY_DIR }
    $tam = Join-Path $dir 'tam'

    function Buoc($t) { Write-Host (KhongDau "`n>> $t") -ForegroundColor Green }
    function GhiDuoc {   # thử ghi thật vào thư mục cài
        try {
            [IO.Directory]::CreateDirectory($dir) | Out-Null
            [IO.File]::WriteAllText("$dir\thu-ghi.txt", 'ok')
            [IO.File]::Delete("$dir\thu-ghi.txt")
            return $true
        } catch { return $false }
    }
    function Tai($url, $out) {
        foreach ($i in 1..3) {
            try { Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $out; return }
            catch { if ($i -eq 3) { throw "Không tải được $url ($($_.Exception.Message))" }; Start-Sleep 5 }
        }
    }
    function Chay($exe, [string[]]$a) {
        # chương trình ngoài ghi ra stderr không phải là lỗi, chỉ xét mã thoát
        $ErrorActionPreference = 'Continue'
        & $exe @a
        if ($LASTEXITCODE) { throw "$(Split-Path $exe -Leaf) báo lỗi, mã $LASTEXITCODE" }
    }

    if (-not [Environment]::Is64BitOperatingSystem) { throw 'Cần Windows 64-bit.' }
    if ((Get-PSDrive ($dir.Substring(0, 1))).Free -lt 8GB) { throw 'Ổ đĩa còn dưới 8 GB trống, bạn dọn bớt rồi chạy lại nhé.' }

    Write-Host (KhongDau "Cài vào $dir")
    if (-not (GhiDuoc)) {
        # Có máy khoá gốc ổ D với tài khoản thường: xin quyền quản trị một lần, chỉ để tạo đúng thư mục này và cho tài khoản này dùng
        Buoc "Windows chưa cho tạo thư mục $dir. Bạn bấm Yes ở cửa sổ vừa hiện để cho phép..."
        $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
        $lenh = "/c mkdir `"$dir`" & icacls `"$dir`" /grant *${sid}:(OI)(CI)F"
        try { Start-Process cmd.exe -ArgumentList $lenh -Verb RunAs -Wait -WindowStyle Hidden } catch { throw "Bạn chưa bấm Yes. Dán lại lệnh để làm lại." }
        if (-not (GhiDuoc)) { throw "Vẫn không ghi được vào $dir." }
    }
    Buoc '1/4 Tải công cụ (khoảng 250 MB)...'
    # cửa sổ máy phụ đang chạy thì đóng lại để thay file
    Get-CimInstance Win32_Process -Filter "Name='cmd.exe'" | Where-Object { $_.CommandLine -like "*$dir\chay.cmd*" } |
        ForEach-Object { taskkill /T /F /PID $_.ProcessId 2>$null | Out-Null }
    if (Test-Path $tam) { Remove-Item $tam -Recurse -Force }
    New-Item -ItemType Directory -Force $tam | Out-Null
    if (-not (Test-Path "$dir\uv.exe")) {
        Tai 'https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip' "$tam\uv.zip"
        Expand-Archive "$tam\uv.zip" "$tam\uv" -Force
        Copy-Item (Get-ChildItem "$tam\uv" -Recurse -Filter uv.exe | Select-Object -First 1).FullName "$dir\uv.exe"
    }
    if (-not (Test-Path "$dir\ffmpeg\ffprobe.exe")) {
        Tai 'https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip' "$tam\ffmpeg.zip"
        Expand-Archive "$tam\ffmpeg.zip" "$tam\ffmpeg" -Force
        New-Item -ItemType Directory -Force "$dir\ffmpeg" | Out-Null
        Get-ChildItem "$tam\ffmpeg" -Recurse -Include ffmpeg.exe, ffprobe.exe | Copy-Item -Destination "$dir\ffmpeg"
    }

    Buoc '2/4 Tải tool...'
    Tai "https://codeload.github.com/$repo/zip/refs/heads/$branch" "$tam\app.zip"
    Expand-Archive "$tam\app.zip" "$tam\app" -Force
    if (Test-Path "$dir\app") { Remove-Item "$dir\app" -Recurse -Force }
    Move-Item (Get-ChildItem "$tam\app" -Directory | Select-Object -First 1).FullName "$dir\app"

    Buoc '3/4 Cài Python riêng cho tool (3-10 phút tuỳ mạng)...'
    $env:UV_PYTHON_INSTALL_DIR = "$dir\python"
    $env:UV_CACHE_DIR = "$dir\uv-cache"
    $py = "$dir\venv\Scripts\python.exe"
    if (-not (Test-Path $py)) { Chay "$dir\uv.exe" @('venv', '-q', '--python', '3.12', '--managed-python', "$dir\venv") }
    Chay "$dir\uv.exe" @('pip', 'install', '-q', '--python', $py, '-r', "$dir\app\requirements-vps.txt", 'msvc-runtime')

    Remove-Item "$dir\uv-cache" -Recurse -Force -ErrorAction SilentlyContinue   # chỉ cần lúc cài, chiếm hơn 1 GB

    # chay.cmd chỉ dùng chữ không dấu: cmd đọc file theo bảng mã của Windows
    @"
@echo off
title May phu lam video
chcp 65001 >nul
cd /d "%~dp0"
set "MAY_DIR=%~dp0."
set "PATH=%~dp0ffmpeg;%PATH%"
set "UV_PYTHON_INSTALL_DIR=%~dp0python"
set "UV_CACHE_DIR=%~dp0uv-cache"
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
:lap
if not exist ban-moi.txt goto chay
rmdir /s /q app
if exist app goto cho
move /y app.new app >nul
del ban-moi.txt
:chay
venv\Scripts\python.exe app\may_windows.py %*
if %errorlevel%==42 goto lap
if %errorlevel%==0 exit /b 0
if not "%~1"=="" exit /b 1
if %errorlevel%==3 pause & exit /b 3
:cho
timeout /t 20 /nobreak >nul
goto lap
"@ -replace "`r?`n", "`r`n" | Set-Content "$dir\chay.cmd" -Encoding ASCII
    Remove-Item $tam -Recurse -Force
    if ($env:MAY_THU) {
        Buoc 'Cài xong. Đang làm thử 2 video ngắn để đo tốc độ (lần đầu tải giọng đọc 900 MB, 5-15 phút)...'
        $env:PATH = "$dir\ffmpeg;$env:PATH"
        $env:PYTHONUTF8 = '1'; $env:HF_HOME = "$dir\giong"; $env:HF_HUB_DISABLE_XET = '1'
        $ErrorActionPreference = 'Continue'
        foreach ($kieu in 'que', '2d') {
            & $py "$dir\app\thu_toc_do.py" "$dir\app" "$dir\thu\$kieu" $kieu 12 40 2>&1 | ForEach-Object { "$_" } | Tee-Object -FilePath "$dir\thu-$kieu.txt" |
                Select-String 'KETQUA|ZeroTTS|Đã đọc|TIENDO|Error|LỖI|lỗi' | ForEach-Object { Write-Host (KhongDau $_.Line.Substring(0, [Math]::Min(200, $_.Line.Length))) }
        }
        Buoc "Thử xong. Chụp màn hình này gửi mình. Video thử nằm ở $dir\thu"
        return
    }

    Buoc '4/4 Ghép với VPS'
    while ($true) {
        if ($env:MAY_MA) { $ma = $env:MAY_MA; $env:MAY_MA = '' }
        else { $ma = Read-Host (KhongDau 'Dán mã bot gửi trong Telegram (lệnh /maytinh) rồi bấm Enter') }
        if (-not $ma.Trim()) { continue }
        & "$dir\chay.cmd" ghep $ma.Trim()
        if ($LASTEXITCODE -eq 0) { break }
    }
    $sh = New-Object -ComObject WScript.Shell
    foreach ($noi in 'Startup', 'Desktop') {   # tự chạy khi mở máy, và một biểu tượng để bật lại bằng tay
        $s = $sh.CreateShortcut((Join-Path ([Environment]::GetFolderPath($noi)) 'May phu lam video.lnk'))
        $s.TargetPath = "$dir\chay.cmd"
        $s.WorkingDirectory = $dir
        $s.WindowStyle = 7
        $s.Save()
    }
    Start-Process "$dir\chay.cmd" -WorkingDirectory $dir -WindowStyle Minimized
    Buoc 'XONG! Máy này đã nhận video cùng VPS. Cửa sổ "May phu lam video" thu nhỏ dưới thanh tác vụ, cứ để đó.'
}

try { Install-MayPhu } catch { Write-Host (KhongDau "`nLỖI: $($_.Exception.Message)`n$($_.InvocationInfo.PositionMessage)`nChụp màn hình này gửi mình.") -ForegroundColor Red }
