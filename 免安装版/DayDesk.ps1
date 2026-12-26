# DayDesk 今日桌面 - 免安装版
# Windows 自带 PowerShell + WinForms，双击 DayDesk-免安装版.bat 即可使用。
# 不需要 Python，不需要 PyInstaller，不联网上传数据。

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()
trap {
    try {
        $log = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "daydesk-error.log"
        $_ | Out-String | Add-Content -LiteralPath $log -Encoding UTF8
        [System.Windows.Forms.MessageBox]::Show("DayDesk 启动或运行出错，详情已写入 daydesk-error.log。`r`n`r`n" + $_.Exception.Message, "DayDesk 出错") | Out-Null
    } catch {}
    break
}

$script:AppDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$script:DataFile = Join-Path $script:AppDir "data.json"
$script:UndoFile = Join-Path $script:AppDir "undo_log.json"
$script:Version = "1.2.2"
$script:LastDuplicateGroups = @()

function New-DefaultData {
    return [pscustomobject]@{
        downloads = Join-Path $env:USERPROFILE "Downloads"
        desktop = Join-Path $env:USERPROFILE "Desktop"
        timerMinutes = 25
        backupSource = Join-Path $env:USERPROFILE "Documents"
        backupDest = ""
        lastBackupAt = ""
        lastTaskDate = (Get-Date -Format "yyyy-MM-dd")
        tasks = @()
        reminders = @()
        notes = ""
        shortcuts = @(
            [pscustomobject]@{ name = "下载文件夹"; target = (Join-Path $env:USERPROFILE "Downloads") },
            [pscustomobject]@{ name = "桌面"; target = (Join-Path $env:USERPROFILE "Desktop") },
            [pscustomobject]@{ name = "文档"; target = (Join-Path $env:USERPROFILE "Documents") },
            [pscustomobject]@{ name = "图片"; target = (Join-Path $env:USERPROFILE "Pictures") }
        )
        focusLogs = @()
        clipboardHistory = @()
        language = ""
    }
}

function Load-Data {
    if (Test-Path $script:DataFile) {
        try {
            $loaded = Get-Content -LiteralPath $script:DataFile -Raw -Encoding UTF8 | ConvertFrom-Json
            $default = New-DefaultData
            foreach ($prop in $default.PSObject.Properties) {
                if (-not $loaded.PSObject.Properties[$prop.Name]) {
                    $loaded | Add-Member -NotePropertyName $prop.Name -NotePropertyValue $prop.Value
                }
            }
            return $loaded
        } catch {
            $backup = Join-Path $script:AppDir ("data.corrupt-" + (Get-Date -Format "yyyyMMddHHmmss") + ".json")
            Copy-Item -LiteralPath $script:DataFile -Destination $backup -Force
        }
    }
    return New-DefaultData
}

$script:Data = Load-Data

$script:Lang = if ($script:Data.language -in @("zh", "en")) { $script:Data.language } elseif ((Get-Culture).Name -like "zh*") { "zh" } else { "en" }
$script:Translations = @{
        "今日概览" = "Today"
        "文件整理" = "Files"
        "待办专注" = "Tasks & Focus"
        "剪贴板与文本" = "Clipboard & Text"
        "电脑维护" = "Maintenance"
        "快捷启动与备份" = "Shortcuts & Backup"
        "设置与数据" = "Settings & Data"
        "刷新概览" = "Refresh"
        "打开下载文件夹" = "Open Downloads"
        "打开桌面文件夹" = "Open Desktop"
        "生成每日简报" = "Daily Report"
        "选文件夹" = "Choose Folder"
        "扫描时包含子文件夹" = "Include subfolders"
        "整理方式" = "Organize by"
        "按类型" = "By type"
        "按月份" = "By month"
        "按类型+月份" = "By type + month"
        "批量重命名前缀" = "Rename prefix"
        "加日期" = "Add date"
        "重命名预览" = "Rename Preview"
        "确认重命名" = "Rename"
        "按文件名搜索" = "Search by name"
        "搜索" = "Search"
        "90天旧文件" = "90-day old files"
        "空文件夹" = "Empty folders"
        "导出重复报告" = "Export duplicate report"
        "扫描" = "Scan"
        "找重复文件" = "Find Duplicates"
        "取消查找" = "Cancel Search"
        "整理预览" = "Organize Preview"
        "确认整理" = "Organize"
        "撤销上一步" = "Undo"
        "打开这个文件夹" = "Open Folder"
        "专注分钟" = "Focus minutes"
        "今日专注" = "Focus today"
        "开始专注" = "Start Focus"
        "暂停" = "Pause"
        "重置计时" = "Reset Timer"
        "待办（双击切换完成；可设优先级和截止日期）" = "Tasks (double-click to toggle; priority and due date supported)"
        "待办（双击切换完成）" = "Tasks (double-click to toggle)"
        "筛选" = "Filter"
        "全部" = "All"
        "未完成" = "Open"
        "已完成" = "Done"
        "逾期" = "Overdue"
        "高" = "High"
        "中" = "Medium"
        "低" = "Low"
        "截止" = "Due"
        "加待办" = "Add Task"
        "切换完成状态" = "Toggle Done"
        "编辑选中" = "Edit Selected"
        "保存修改" = "Save Edit"
        "删除选中待办" = "Delete Task"
        "重置今日待办" = "Reset Today's Tasks"
        "提醒（格式 14:30；程序开着时到点弹窗）" = "Reminders (14:30; popup while app is open)"
        "提醒（14:30；程序开着时弹窗）" = "Reminders (14:30; popup while app is open)"
        "每天" = "Daily"
        "工作日" = "Weekdays"
        "只提醒一次" = "Once"
        "加提醒" = "Add Reminder"
        "删除选中提醒" = "Delete Reminder"
        "随手记（自动保存到本机）" = "Notes (saved locally)"
        "随手记" = "Notes"
        "保存随手记" = "Save Notes"
        "把文字粘贴到下面，或点「读取剪贴板」。处理结果可一键复制。" = "Paste text below, or click Read Clipboard. Copy the result with one click."
        "把文字粘贴到上面，或点「读取剪贴板」。" = "Paste text above, or click Read Clipboard."
        "读取剪贴板" = "Read Clipboard"
        "复制结果" = "Copy Result"
        "查看本次剪贴板记录" = "View Clipboard History"
        "去空行和首尾空格" = "Trim Lines"
        "去空行" = "Trim Lines"
        "删除重复行" = "Remove Duplicate Lines"
        "删重复行" = "Remove Duplicates"
        "合并成一行" = "Join Lines"
        "合并一行" = "Join Lines"
        "转大写" = "Uppercase"
        "转小写" = "Lowercase"
        "格式化 JSON" = "Format JSON"
        "提取链接" = "Extract Links"
        "清理链接跟踪参数" = "Clean Link Parameters"
        "清理链接参数" = "Clean Links"
        "提取邮箱/手机号" = "Extract Email/Phone"
        "提取邮箱/手机" = "Extract Email/Phone"
        "提取邮箱手机" = "Extract Email/Phone"
        "强密码长度" = "Password length"
        "生成强密码" = "Generate Password"
        "统计字数" = "Count Characters"
        "剪贴板记录（默认只记本次运行；可在「设置与数据」开启长期保存）" = "Clipboard history (this session only by default; enable long-term saving in Settings)"
        "剪贴板记录（双击载入）" = "Clipboard history (double-click to load)"
        "置顶/取消置顶" = "Pin/Unpin"
        "清空记录" = "Clear History"
        "看哪里占空间" = "Check Disk Usage"
        "看开机启动项" = "Startup Items"
        "看本机网络" = "Network Info"
        "看所有磁盘" = "All Drives"
        "看占用内存的程序" = "Memory-heavy Apps"
        "占用内存的程序" = "Memory-heavy Apps"
        "看已安装软件" = "Installed Apps"
        "卸载选中软件" = "Uninstall Selected"
        "扫描残留" = "Scan Leftovers"
        "删除选中残留" = "Delete Selected Leftovers"
        "打开安装文件夹" = "Open Install Folder"
        "搜索软件" = "Search apps"
        "刷新列表" = "Refresh List"
        "已安装软件" = "Installed Apps"
        "打开 Windows 存储设置" = "Open Windows Storage Settings"
        "打开存储设置" = "Open Storage Settings"
        "Ping 地址" = "Ping address"
        "开始 Ping" = "Start Ping"
        "定时关机分钟" = "Shutdown in minutes"
        "定时关机" = "Schedule Shutdown"
        "定时重启" = "Schedule Restart"
        "取消定时关机" = "Cancel Shutdown"
        "常用文件夹、程序和网址（双击打开）" = "Folders, apps and websites (double-click to open)"
        "名称" = "Name"
        "路径或网址" = "Path or URL"
        "选文件/文件夹" = "Choose File/Folder"
        "打开选中项" = "Open Selected"
        "添加快捷方式" = "Add Shortcut"
        "删除选中项" = "Delete Selected"
        "简单备份：只复制新增/改过的文件，不删除备份里的旧文件" = "Simple backup: copies new/changed files only; never deletes old backup files"
        "简单备份：只复制新增/改过的文件，不删除旧备份" = "Simple backup: copies new/changed files only"
        "要备份的文件夹" = "Folder to back up"
        "备份到哪里" = "Backup destination"
        "选择" = "Choose"
        "备份预览" = "Backup Preview"
        "确认备份" = "Back Up"
        "检查备份" = "Verify Backup"
        "从备份恢复" = "Restore Backup"
        "上次备份：还没备份过" = "Last backup: never"
        "界面字体大小（保存后重启 DayDesk 生效）" = "Font size (restart DayDesk to apply)"
        "保存字体大小" = "Save Font Size"
        "长期保存剪贴板记录（默认关闭，更保护隐私）" = "Keep clipboard history long-term (off by default for privacy)"
        "导出全部数据" = "Export All Data"
        "导入数据" = "Import Data"
        "打开数据文件夹" = "Open Data Folder"
        "语言 / Language" = "Language / 语言"
        "保存语言（重启生效）" = "Save Language (restart to apply)"
        "就绪" = "Ready"
        "概览已刷新" = "Overview refreshed"
        "正在刷新概览……" = "Refreshing overview..."
        "数据已导出" = "Data exported"
        "随手记已保存" = "Notes saved"
        "结果已复制到剪贴板" = "Result copied to clipboard"
        "空间统计完成" = "Disk check complete"
        "正在统计空间……" = "Checking disk usage..."
        "重复文件查找完成" = "Duplicate search complete"
        "正在找重复文件，大文件多时会慢……" = "Finding duplicates; large files may take a while..."
        "重复文件报告已保存" = "Duplicate report saved"
        "确认" = "Confirm"
        "导入失败" = "Import failed"
        "时间到" = "Time's up"
        "提醒" = "Reminder"
        "【电脑状态】" = "[Computer]"
        "时间：" = "Time: "
        "系统：" = "System: "
        "内存：共" = "Memory: "
        "空闲" = "free"
        "C 盘：剩余" = "C drive: "
        "已用" = "used"
        "【下载文件夹】" = "[Downloads]"
        "【桌面】" = "[Desktop]"
        "文件夹：" = "Folder: "
        "文件：" = "Files: "
        "个｜总大小：" = " | Total: "
        "分类：" = "Categories:"
        "最大的文件：" = "Largest files:"
        "【今日待办】" = "[Today's tasks]"
        "今天还没有待办，去「待办专注」添加。" = "No tasks today. Add one in Tasks & Focus."
        "【提醒】" = "[Reminders]"
        "没有提醒。" = "No reminders."
        "今日专注：" = "Focus today: "
        "分钟" = "minutes"
        "其他" = "Other"
        "视频" = "Video"
        "图片" = "Images"
        "音频" = "Audio"
        "文档" = "Documents"
        "压缩包" = "Archives"
        "安装包" = "Installers"
        "代码" = "Code"
        "个，共" = "files, total"
        "文件 0 个，共" = "0 files, total"
        "先清大文件。" = "clean large files first."
        "系统盘剩余不到" = "System drive has less than"
        "（不代表没显卡）" = "(does not mean no GPU)"
        "未检测到" = "Not detected"
        "线程：" = "Threads: "
        "这里只检查和打开系统页面，不自动删除文件、不改注册表。" = "This page only checks and opens system pages. It does not delete files or change the registry."
        "先看哪里占空间，再决定要不要清理。下载、桌面和文档里的个人文件不要乱删。" = "Check what uses space first, then decide what to clean. Do not delete personal files in Downloads, Desktop or Documents."
        "先看哪里占空间，再决定要不要清理。" = "Check what uses space first, then decide what to clean."
        "先点「扫描」看这个文件夹有什么；点「整理预览」只预览，不会动文件。" = "Click Scan to see this folder. Organize Preview only previews; it does not move files."
        "常见占空间位置（只统计，不删除）：" = "Common space users (counted only, nothing deleted):"
        "个文件，" = " files, "
        "（文件太多，只统计前一部分）" = " (too many files; only the first part was counted)"
        "建议：先看下载文件夹和桌面，再用 Windows“设置 -> 系统 -> 存储”清理临时文件。" = "Tip: check Downloads and Desktop first, then use Windows Settings -> System -> Storage for temp files."
        "开机启动项检查只支持 Windows。" = "Startup item check is Windows only."
        "没读到开机启动项。" = "No startup items found."
        "开机启动项共" = "Startup items:"
        "个（只读列表，不在这里修改）：" = " (read-only list):"
        "要关闭启动项：按 Ctrl+Shift+Esc 打开任务管理器 -> 启动应用。" = "To disable one: press Ctrl+Shift+Esc, open Task Manager -> Startup apps."
        "本机 IPv4：" = "Local IPv4: "
        "未读到" = "not found"
        "网络不通时先 Ping 网关或 1.1.1.1。" = "If the network is down, ping your gateway or 1.1.1.1 first."
        "磁盘空间：" = "Disk space:"
        "共" = "total"
        "，剩余" = ", free "
        "，已用" = ", used "
        "没读到进程列表。" = "No process list found."
        "占用内存较多的程序（只读，不在这里结束进程）：" = "Memory-heavy apps (read-only):"
        "电脑卡时先看排在前面的程序，确认不用了再到任务管理器关闭。" = "If the PC is slow, check the top apps and close unused ones in Task Manager."
        "已安装软件列表只支持 Windows。" = "Installed apps list is Windows only."
        "已安装软件共" = "Installed apps:"
        "个。选中后点「卸载选中软件」，卸载完再点「扫描残留」。" = ". Select one and click Uninstall Selected; after uninstalling, click Scan Leftovers."
        "先在列表里选中一个软件。" = "Select an app in the list first."
        "确认卸载" = "Confirm uninstall"
        "将运行它自己的卸载程序：" = "Its own uninstaller will run:"
        "（没有登记卸载命令）" = "(no uninstall command registered)"
        "这个软件没有登记卸载命令，请用 Windows 设置卸载。" = "This app has no registered uninstall command. Use Windows Settings."
        "卸载只支持 Windows。" = "Uninstall is Windows only."
        "启动卸载程序失败：" = "Failed to start uninstaller: "
        "找到" = "Found"
        "个疑似残留。确认不要了再选中点「删除选中残留」；点「刷新列表」回到软件列表。" = " possible leftovers. Select and click Delete Selected Leftovers only if sure; Refresh List returns to apps."
        "没找到明显残留。点「刷新列表」回到软件列表。" = "No obvious leftovers found. Click Refresh List to return to apps."
        "先扫描残留，再选中要删除的项。" = "Scan leftovers first, then select items to delete."
        "确认删除残留" = "Confirm deleting leftovers"
        "确定删除选中的残留文件夹吗？删了不能恢复。" = "Delete the selected leftover folders? This cannot be undone."
        "这个软件没有登记安装文件夹。" = "This app has no registered install folder."
        "已删除" = "Deleted"
        "个残留项。" = " leftover items."
        "跳过" = "Skipped"
        "个（不在安全目录内或删不掉，可能需要管理员权限）。" = " (outside safe folders or could not be deleted; may need admin rights)."
        "没有可处理的文件。正在下载的半成品会自动跳过。" = "No files to process. Partial downloads are skipped automatically."
        "没有可处理的文件。" = "No files to process."
        "没找到重复文件。" = "No duplicate files found."
        "没有可撤销的记录。" = "Nothing to undo."
        "已撤销" = "Undid"
        "个文件。" = " files."
        "完成，处理了" = "done, processed"
        "不满意就点「撤销上一步」。" = "Click Undo if you do not like the result."
        "没有超过 90 天没改过的文件。" = "No files untouched for over 90 days."
        "没有空文件夹。" = "No empty folders."
        "上次备份：" = "Last backup: "
        "还没备份过" = "No backup yet"
        "备份完成：复制" = "Backup complete: copied"
        "个文件，共" = " files, total"
        "恢复完成：复制" = "Restore complete: copied"
        "已设置" = "Set to"
        "分钟后关机。后悔了点「取消定时关机」。" = "minutes to shut down. Click Cancel Shutdown to undo."
        "分钟后重启。" = "minutes to restart."
        "已尝试取消定时关机/重启。" = "Tried to cancel the scheduled shutdown/restart."
        "定时关机只支持 Windows。" = "Scheduled shutdown is Windows only."
        "已取消定时关机/重启。" = "Scheduled shutdown/restart cancelled."
        "地址格式不对，只填域名或 IP，例如 1.1.1.1" = "Invalid address. Enter a domain or IP, e.g. 1.1.1.1"
        "Ping 失败：" = "Ping failed: "
        "只支持 Windows" = "Windows only"
        "今日桌面" = "Today Desktop"
        "免安装版" = "No-install"
        "正在读取电脑状态、下载文件夹和桌面……" = "Reading PC status, Downloads and Desktop..."
        "正在扫描……" = "Scanning..."
        "扫描文件夹" = "Scan Folder"
        "整理文件" = "Organize Files"
        "搜索文件" = "Search Files"
        "查找旧文件" = "Find Old Files"
        "查找空文件夹" = "Find Empty Folders"
        "导出报告" = "Export Report"
        "统计空间" = "Disk Usage"
        "读取启动项" = "Startup Items"
        "读取进程" = "Processes"
        "备份文件" = "Back Up"
        "恢复备份" = "Restore Backup"
        "中……" = "..."
        "完成" = "Done"
        "失败" = "Failed"

}
function Tr([string]$Text) {
    if ($script:Lang -ne "en" -or -not $Text) { return $Text }
    if ($script:Translations.ContainsKey($Text)) { return $script:Translations[$Text] }
    $result = $Text
    foreach ($key in ($script:Translations.Keys | Sort-Object Length -Descending)) {
        if ($result.Contains($key)) { $result = $result.Replace($key, $script:Translations[$key]) }
    }
    return $result
}
function Set-Status([string]$Text) { $status.Text = Tr $Text }
function Untr([string]$Text) {
    foreach ($key in $script:Translations.Keys) {
        if ($script:Translations[$key] -eq $Text) { return $key }
    }
    return $Text
}

function Save-Data {
    $tmp = $script:DataFile + ".tmp"
    $script:Data | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $tmp -Encoding UTF8
    Move-Item -LiteralPath $tmp -Destination $script:DataFile -Force
}

function Format-Size([double]$Bytes) {
    $units = @("B", "KB", "MB", "GB", "TB")
    $value = $Bytes
    $index = 0
    while ($value -ge 1024 -and $index -lt $units.Count - 1) {
        $value = $value / 1024
        $index++
    }
    if ($index -eq 0) { return ("{0:N0}{1}" -f $value, $units[$index]) }
    return ("{0:N1}{1}" -f $value, $units[$index])
}

function Get-Category([string]$Extension) {
    switch ($Extension.ToLowerInvariant()) {
        { $_ -in @(".mp4", ".mkv", ".mov", ".avi", ".wmv", ".flv", ".webm") } { return "视频" }
        { $_ -in @(".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".heic") } { return "图片" }
        { $_ -in @(".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a") } { return "音频" }
        { $_ -in @(".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".md", ".csv") } { return "文档" }
        { $_ -in @(".zip", ".rar", ".7z", ".tar", ".gz") } { return "压缩包" }
        { $_ -in @(".exe", ".msi", ".dmg", ".pkg") } { return "安装包" }
        { $_ -in @(".py", ".js", ".ts", ".html", ".css", ".java", ".c", ".cpp", ".cs", ".json") } { return "代码" }
        default { return "其他" }
    }
}

function Get-Files([string]$Folder, [bool]$Recursive) {
    if (-not (Test-Path -LiteralPath $Folder)) { return @() }
    if ($Recursive) {
        return @(Get-ChildItem -LiteralPath $Folder -File -Recurse -Force -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch "\\\." })
    }
    return @(Get-ChildItem -LiteralPath $Folder -File -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -notlike ".*" })
}

function Get-ScanText([string]$Folder, [bool]$Recursive) {
    if (-not (Test-Path -LiteralPath $Folder)) { return "文件夹不存在：$Folder" }
    $files = Get-Files $Folder $Recursive
    $total = ($files | Measure-Object Length -Sum).Sum
    if ($null -eq $total) { $total = 0 }
    $lines = New-Object System.Collections.Generic.List[string]
    $lines.Add("文件夹：$Folder")
    $lines.Add("文件：$($files.Count) 个｜总大小：$(Format-Size $total)")
    $lines.Add("")
    $lines.Add("分类：")
    $files | Group-Object { Get-Category $_.Extension } | Sort-Object Count -Descending | ForEach-Object {
        $size = ($_.Group | Measure-Object Length -Sum).Sum
        $lines.Add("- $($_.Name)：$($_.Count) 个，$(Format-Size $size)")
    }
    $lines.Add("")
    $lines.Add("最大的文件：")
    $files | Sort-Object Length -Descending | Select-Object -First 10 | ForEach-Object {
        $lines.Add("- $($_.Name)｜$(Format-Size $_.Length)｜$($_.LastWriteTime.ToString('yyyy-MM-dd HH:mm'))")
    }
    return ($lines -join "`r`n")
}

function Get-UniquePath([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return $Path }
    $dir = Split-Path -Parent $Path
    $name = [System.IO.Path]::GetFileNameWithoutExtension($Path)
    $ext = [System.IO.Path]::GetExtension($Path)
    for ($i = 1; $i -lt 1000; $i++) {
        $candidate = Join-Path $dir ("{0} ({1}){2}" -f $name, $i, $ext)
        if (-not (Test-Path -LiteralPath $candidate)) { return $candidate }
    }
    return $Path
}

function Get-OrganizePlan([string]$Folder, [string]$Mode) {
    $partial = @(".part", ".crdownload", ".download", ".tmp")
    $plan = @()
    foreach ($file in (Get-Files $Folder $false)) {
        if ($partial -contains $file.Extension.ToLowerInvariant()) { continue }
        $category = Get-Category $file.Extension
        $month = $file.LastWriteTime.ToString("yyyy-MM")
        $group = $category
        if ($Mode -eq "按月份") { $group = $month }
        if ($Mode -eq "按类型+月份") { $group = Join-Path $category $month }
        $dest = Join-Path (Join-Path (Join-Path $Folder "_DayDesk整理") $group) $file.Name
        $plan += [pscustomobject]@{ src = $file.FullName; dest = $dest }
    }
    return $plan
}

function Get-RenamePlan([string]$Folder, [string]$Prefix, [bool]$AddDate) {
    $cleanPrefix = ($Prefix -replace '[\\/:*?"<>|]', "_").Trim()
    if (-not $cleanPrefix) { $cleanPrefix = "文件" }
    $datePart = ""
    if ($AddDate) { $datePart = (Get-Date -Format "yyyyMMdd") + "_" }
    $plan = @()
    $index = 1
    foreach ($file in ((Get-Files $Folder $false) | Sort-Object Name)) {
        if (@(".part", ".crdownload", ".download", ".tmp") -contains $file.Extension.ToLowerInvariant()) { continue }
        $newName = "{0}{1}_{2:D3}{3}" -f $datePart, $cleanPrefix, $index, $file.Extension.ToLowerInvariant()
        $dest = Join-Path $Folder $newName
        if ($dest -ne $file.FullName) {
            $plan += [pscustomobject]@{ src = $file.FullName; dest = $dest }
        }
        $index++
    }
    return $plan
}

function Load-UndoBatches {
    if (Test-Path $script:UndoFile) {
        try {
            $raw = Get-Content -LiteralPath $script:UndoFile -Raw -Encoding UTF8 | ConvertFrom-Json
            $items = @($raw)
            if ($items.Count -gt 0 -and $items[0].PSObject.Properties["src"]) {
                return @(,@($items))
            }
            return $items
        } catch { return @() }
    }
    return @()
}

function Save-UndoBatches($Batches) {
    $list = New-Object System.Collections.ArrayList
    foreach ($batch in @($Batches | Select-Object -Last 20)) {
        $batchList = New-Object System.Collections.ArrayList
        foreach ($move in @($batch)) { [void]$batchList.Add($move) }
        [void]$list.Add($batchList)
    }
    ConvertTo-Json -InputObject $list -Depth 6 | Set-Content -LiteralPath $script:UndoFile -Encoding UTF8
}

function Apply-Plan($Plan) {
    $moves = @()
    foreach ($item in @($Plan)) {
        if (-not (Test-Path -LiteralPath $item.src)) { continue }
        $destDir = Split-Path -Parent $item.dest
        if (-not (Test-Path -LiteralPath $destDir)) { New-Item -ItemType Directory -Path $destDir -Force | Out-Null }
        $dest = Get-UniquePath $item.dest
        Move-Item -LiteralPath $item.src -Destination $dest
        $moves += [pscustomobject]@{ src = $item.src; dest = $dest }
    }
    if ($moves.Count -gt 0) {
        $batches = @(Load-UndoBatches)
        $batches += ,@($moves)
        Save-UndoBatches $batches
    }
    return $moves
}

function Undo-Last {
    $batches = @(Load-UndoBatches)
    if ($batches.Count -eq 0) { return 0 }
    $last = @($batches[$batches.Count - 1])
    $count = 0
    foreach ($item in $last) {
        if (Test-Path -LiteralPath $item.dest) {
            $dir = Split-Path -Parent $item.src
            if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
            Move-Item -LiteralPath $item.dest -Destination (Get-UniquePath $item.src)
            $count++
        }
    }
    if ($batches.Count -gt 1) {
        Save-UndoBatches @($batches[0..($batches.Count - 2)])
    } else {
        Save-UndoBatches @()
    }
    return $count
}

function Get-BackupPlan([string]$Source, [string]$Dest) {
    $plan = @()
    if (-not (Test-Path -LiteralPath $Source) -or -not $Dest) { return $plan }
    $sourceFull = [System.IO.Path]::GetFullPath($Source).TrimEnd("\")
    $destFull = [System.IO.Path]::GetFullPath($Dest).TrimEnd("\")
    if ($sourceFull -eq $destFull) { return $plan }
    foreach ($file in (Get-Files $Source $true)) {
        if ($file.FullName.StartsWith($destFull + "\", [System.StringComparison]::OrdinalIgnoreCase)) { continue }
        $relative = $file.FullName.Substring($sourceFull.Length).TrimStart("\")
        $target = Join-Path $Dest $relative
        $needs = $true
        if (Test-Path -LiteralPath $target) {
            $targetInfo = Get-Item -LiteralPath $target
            $needs = ($file.Length -ne $targetInfo.Length) -or ($file.LastWriteTime -gt $targetInfo.LastWriteTime.AddSeconds(1))
        }
        if ($needs) {
            $plan += [pscustomobject]@{ src = $file.FullName; dest = $target; size = $file.Length }
        }
    }
    return $plan
}

function Apply-Backup($Plan) {
    $copied = 0
    $size = 0
    foreach ($item in @($Plan)) {
        if (-not (Test-Path -LiteralPath $item.src)) { continue }
        $dir = Split-Path -Parent $item.dest
        if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
        Copy-Item -LiteralPath $item.src -Destination $item.dest -Force
        $copied++
        $size += $item.size
    }
    return [pscustomobject]@{ copied = $copied; size = $size }
}

function Open-Target([string]$Target) {
    if (-not $Target) { return "目标是空的。" }
    try {
        Start-Process $Target
        return "已打开：$Target"
    } catch {
        return "打开失败：$($_.Exception.Message)"
    }
}


# ---------- 界面 ----------
$form = New-Object System.Windows.Forms.Form
$form.Text = Tr "DayDesk 今日桌面 免安装版 v$script:Version"
$form.Size = New-Object System.Drawing.Size(1080, 820)
$form.MinimumSize = New-Object System.Drawing.Size(920, 700)
$form.StartPosition = "CenterScreen"
$form.Font = New-Object System.Drawing.Font("Microsoft YaHei UI", 10.5)
$form.BackColor = [System.Drawing.ColorTranslator]::FromHtml("#F2F5F9")

$status = New-Object System.Windows.Forms.Label
$status.Location = New-Object System.Drawing.Point(12, 8)
$status.Size = New-Object System.Drawing.Size(1020, 26)
$status.ForeColor = [System.Drawing.ColorTranslator]::FromHtml("#475467")
$status.Font = New-Object System.Drawing.Font("Microsoft YaHei UI", 10, [System.Drawing.FontStyle]::Bold)
Set-Status ("就绪｜免安装版｜不用 Python｜不用 PyInstaller｜数据只保存在本机")
$form.Controls.Add($status)

$tabs = New-Object System.Windows.Forms.TabControl
$tabs.Location = New-Object System.Drawing.Point(10, 38)
$tabs.Size = New-Object System.Drawing.Size(1040, 740)
$tabs.Anchor = "Top,Bottom,Left,Right"
$tabs.ItemSize = New-Object System.Drawing.Size(138, 40)
$tabs.SizeMode = "Fixed"
$tabs.Font = New-Object System.Drawing.Font("Microsoft YaHei UI", 11, [System.Drawing.FontStyle]::Bold)
$tabs.Padding = New-Object System.Drawing.Point(18, 8)
$form.Controls.Add($tabs)

function New-Tab([string]$Title) {
    $page = New-Object System.Windows.Forms.TabPage
    $page.Text = Tr $Title
    $page.Padding = New-Object System.Windows.Forms.Padding(16)
    $page.BackColor = [System.Drawing.Color]::White
    $page.Font = New-Object System.Drawing.Font("Microsoft YaHei UI", 10.5)
    $tabs.TabPages.Add($page)
    return $page
}

function Add-Label($Parent, [string]$Text, [int]$X, [int]$Y, [int]$W = 300) {
    $label = New-Object System.Windows.Forms.Label
    $label.Text = Tr $Text
    $label.Location = New-Object System.Drawing.Point($X, $Y)
    $label.Size = New-Object System.Drawing.Size($W, 28)
    $label.ForeColor = [System.Drawing.ColorTranslator]::FromHtml("#344054")
    $Parent.Controls.Add($label)
    return $label
}

function Add-Button($Parent, [string]$Text, [int]$X, [int]$Y, [int]$W = 140) {
    $button = New-Object System.Windows.Forms.Button
    $button.Text = Tr $Text
    $button.Location = New-Object System.Drawing.Point($X, $Y)
    $button.Size = New-Object System.Drawing.Size($W, 42)
    $button.FlatStyle = "Flat"
    $button.BackColor = [System.Drawing.Color]::White
    $button.ForeColor = [System.Drawing.ColorTranslator]::FromHtml("#1D2939")
    $button.FlatAppearance.BorderColor = [System.Drawing.ColorTranslator]::FromHtml("#CBD5E1")
    $button.FlatAppearance.BorderSize = 1
    $button.FlatAppearance.MouseOverBackColor = [System.Drawing.ColorTranslator]::FromHtml("#EAF1FE")
    $button.FlatAppearance.MouseDownBackColor = [System.Drawing.ColorTranslator]::FromHtml("#DCE9FD")
    $button.Cursor = [System.Windows.Forms.Cursors]::Hand
    $Parent.Controls.Add($button)
    return $button
}

function Add-TextBox($Parent, [int]$X, [int]$Y, [int]$W, [int]$H, [bool]$Multiline = $false) {
    $box = New-Object System.Windows.Forms.TextBox
    $box.Location = New-Object System.Drawing.Point($X, $Y)
    $box.Size = New-Object System.Drawing.Size($W, $H)
    $box.Multiline = $Multiline
    $box.BorderStyle = "FixedSingle"
    $box.BackColor = [System.Drawing.ColorTranslator]::FromHtml("#FCFDFE")
    $box.ForeColor = [System.Drawing.ColorTranslator]::FromHtml("#1D2939")
    if ($Multiline) { $box.Font = New-Object System.Drawing.Font("Microsoft YaHei UI", 11) }
    if ($Multiline) {
        $box.ScrollBars = "Vertical"
        $box.WordWrap = $true
    }
    $Parent.Controls.Add($box)
    return $box
}

function Add-ListBox($Parent, [int]$X, [int]$Y, [int]$W, [int]$H) {
    $list = New-Object System.Windows.Forms.ListBox
    $list.Location = New-Object System.Drawing.Point($X, $Y)
    $list.Size = New-Object System.Drawing.Size($W, $H)
    $list.ItemHeight = 34
    $list.IntegralHeight = $false
    $list.BorderStyle = "FixedSingle"
    $list.BackColor = [System.Drawing.Color]::White
    $list.ForeColor = [System.Drawing.ColorTranslator]::FromHtml("#1D2939")
    $list.Font = New-Object System.Drawing.Font("Microsoft YaHei UI", 11)
    $Parent.Controls.Add($list)
    return $list
}

function Show-Message([string]$Text, [string]$Title = "DayDesk") {
    [System.Windows.Forms.MessageBox]::Show((Tr $Text), (Tr $Title)) | Out-Null
}

function Confirm-Action([string]$Text) {
    return ([System.Windows.Forms.MessageBox]::Show((Tr $Text), (Tr "确认"), "YesNo", "Question") -eq "Yes")
}

# 1. 今日概览
$tabToday = New-Tab "今日概览"
$todayBox = Add-TextBox $tabToday 12 58 990 560 $true
$todayBox.ReadOnly = $true

function Refresh-Today {
    Set-Status ("正在刷新概览……")
    $form.Refresh()
    $os = Get-CimInstance Win32_OperatingSystem
    $cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
    $disk = Get-PSDrive -Name C -ErrorAction SilentlyContinue
    $memoryTotal = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
    $memoryFree = [math]::Round($os.FreePhysicalMemory / 1MB, 1)
    $tasks = @($script:Data.tasks | ForEach-Object { "$(if ($_.done) {'✅'} else {'⬜'}) [$($_.priority)] $($_.text)" })
    if ($tasks.Count -eq 0) { $tasks = @("今天还没有待办，去「待办专注」添加。") }
    $reminders = @($script:Data.reminders | ForEach-Object { "$($_.time) [$($_.repeat)] $($_.text)" })
    if ($reminders.Count -eq 0) { $reminders = @("没有提醒。") }
    $today = Get-Date -Format "yyyy-MM-dd"
    $focus = ($script:Data.focusLogs | Where-Object { $_.date -eq $today } | Measure-Object minutes -Sum).Sum
    if ($null -eq $focus) { $focus = 0 }
    $todayBox.Text = (@"
【电脑状态】
时间：$(Get-Date -Format "yyyy-MM-dd HH:mm")
系统：$($os.Caption)
CPU：$($cpu.Name)
内存：共 ${memoryTotal}GB，空闲 ${memoryFree}GB
C 盘：剩余 $(Format-Size $disk.Free)，已用 $(Format-Size $disk.Used)

【下载文件夹】
$(Get-ScanText $script:Data.downloads $false)

【桌面】
$(Get-ScanText $script:Data.desktop $false)

【今日待办】
$($tasks -join "`r`n")

【提醒】
$($reminders -join "`r`n")

今日专注：$focus 分钟
"@) -replace "`r?`n", "`r`n"
    $todayBox.Text = Tr $todayBox.Text
    Set-Status ("概览已刷新")
}

$btn = Add-Button $tabToday "刷新概览" 12 12 130
$btn.Add_Click({ Refresh-Today })
$btn = Add-Button $tabToday "打开下载文件夹" 152 12 160
$btn.Add_Click({ Set-Status (Open-Target $script:Data.downloads) })
$btn = Add-Button $tabToday "打开桌面文件夹" 322 12 160
$btn.Add_Click({ Set-Status (Open-Target $script:Data.desktop) })

# 2. 文件整理
$tabFiles = New-Tab "文件整理"
$folderBox = Add-TextBox $tabFiles 12 12 760 32
$folderBox.Text = $script:Data.downloads
$btn = Add-Button $tabFiles "选文件夹" 782 10 120
$btn.Add_Click({
    $dialog = New-Object System.Windows.Forms.FolderBrowserDialog
    if ($dialog.ShowDialog() -eq "OK") { $folderBox.Text = $dialog.SelectedPath }
})
$recursiveCheck = New-Object System.Windows.Forms.CheckBox
$recursiveCheck.Text = Tr "扫描时包含子文件夹"
$recursiveCheck.Location = New-Object System.Drawing.Point(12, 52)
$recursiveCheck.Size = New-Object System.Drawing.Size(210, 28)
$tabFiles.Controls.Add($recursiveCheck)
Add-Label $tabFiles "整理方式" 240 54 80 | Out-Null
$organizeMode = New-Object System.Windows.Forms.ComboBox
$organizeMode.Items.AddRange(@((Tr "按类型"), (Tr "按月份"), (Tr "按类型+月份")))
$organizeMode.SelectedIndex = 0
$organizeMode.DropDownStyle = "DropDownList"
$organizeMode.Location = New-Object System.Drawing.Point(325, 50)
$organizeMode.Size = New-Object System.Drawing.Size(150, 30)
$tabFiles.Controls.Add($organizeMode)
$fileBox = Add-TextBox $tabFiles 12 92 990 390 $true
$fileBox.ReadOnly = $true

function Save-Folder {
    $script:Data.downloads = $folderBox.Text
    Save-Data
}

function Show-Plan($Plan, [string]$Title) {
    $items = @($Plan)
    if ($items.Count -eq 0) {
        $fileBox.Text = Tr "没有可处理的文件。正在下载的半成品会自动跳过。"
        return
    }
    $lines = @("$Title：共 $($items.Count) 个文件", "")
    $lines += @($items | Select-Object -First 100 | ForEach-Object { "$(Split-Path $_.src -Leaf)  ->  $(Split-Path $_.dest -Leaf)" })
    $fileBox.Text = Tr ($lines -join "`r`n")
}

function Apply-PlanWithConfirm($Plan, [string]$Label) {
    $items = @($Plan)
    if ($items.Count -eq 0) { Show-Message "没有可处理的文件。" $Label; return }
    if (-not (Confirm-Action "确定处理这 $($items.Count) 个文件吗？完成后可连续撤销最近 20 次。")) { return }
    $moves = Apply-Plan $items
    $fileBox.Text = Tr "$Label 完成，处理了 $($moves.Count) 个文件。`r`n不满意就点「撤销上一步」。"
}

$btn = Add-Button $tabFiles "扫描" 12 496 110
$btn.Add_Click({ Save-Folder; $fileBox.Text = Tr (Get-ScanText $folderBox.Text $recursiveCheck.Checked) })
$btn = Add-Button $tabFiles "找重复文件" 132 496 140
$btn.Add_Click({
    Save-Folder
    Set-Status ("正在找重复文件，大文件多时会慢……")
    $form.Refresh()
    $files = Get-Files $folderBox.Text $true | Where-Object { $_.Length -gt 0 }
    $groups = @()
    foreach ($sizeGroup in ($files | Group-Object Length | Where-Object { $_.Count -gt 1 })) {
        $hashed = @($sizeGroup.Group | ForEach-Object {
            [pscustomobject]@{ file = $_; hash = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash }
        })
        foreach ($hashGroup in ($hashed | Group-Object hash | Where-Object { $_.Count -gt 1 })) {
            $groups += [pscustomobject]@{
                size = [long]$sizeGroup.Name
                wasted = [long]$sizeGroup.Name * ($hashGroup.Count - 1)
                files = @($hashGroup.Group | ForEach-Object { $_.file.FullName })
            }
        }
    }
    $script:LastDuplicateGroups = $groups
    if ($groups.Count -eq 0) {
        $fileBox.Text = Tr "没找到重复文件。"
    } else {
        $lines = @("找到 $($groups.Count) 组重复文件，只列出来，不自动删除。", "")
        foreach ($group in $groups) {
            $lines += "每份 $(Format-Size $group.size)，多占 $(Format-Size $group.wasted)："
            $lines += @($group.files | ForEach-Object { "  $_" })
            $lines += ""
        }
        $fileBox.Text = Tr ($lines -join "`r`n")
    }
    Set-Status ("重复文件查找完成")
})
$btn = Add-Button $tabFiles "整理预览" 282 496 120
$btn.Add_Click({ Save-Folder; Show-Plan (Get-OrganizePlan $folderBox.Text (Untr $organizeMode.Text)) "整理预览" })
$btn = Add-Button $tabFiles "确认整理" 412 496 120
$btn.Add_Click({ Save-Folder; Apply-PlanWithConfirm (Get-OrganizePlan $folderBox.Text (Untr $organizeMode.Text)) "整理文件" })
$btn = Add-Button $tabFiles "撤销上一步" 542 496 140
$btn.Add_Click({
    $count = Undo-Last
    if ($count -gt 0) { $fileBox.Text = Tr "已撤销 $count 个文件。" } else { $fileBox.Text = Tr "没有可撤销的记录。" }
})
$btn = Add-Button $tabFiles "导出重复报告" 692 496 160
$btn.Add_Click({
    if (@($script:LastDuplicateGroups).Count -eq 0) { Show-Message "先点「找重复文件」，找到后再导出。"; return }
    $dialog = New-Object System.Windows.Forms.SaveFileDialog
    $dialog.Filter = "文本文件 (*.txt)|*.txt"
    $dialog.FileName = "重复文件报告.txt"
    if ($dialog.ShowDialog() -eq "OK") {
        $lines = @("DayDesk 重复文件报告｜$(Get-Date -Format 'yyyy-MM-dd HH:mm')", "")
        foreach ($group in $script:LastDuplicateGroups) {
            $lines += "每份 $(Format-Size $group.size)，多占 $(Format-Size $group.wasted)"
            $lines += @($group.files)
            $lines += ""
        }
        $lines | Set-Content -LiteralPath $dialog.FileName -Encoding UTF8
        Set-Status ("重复文件报告已保存")
    }
})

Add-Label $tabFiles "批量重命名前缀" 12 548 140 | Out-Null
$renamePrefix = Add-TextBox $tabFiles 155 544 180 32
$renamePrefix.Text = Tr "文件"
$renameDate = New-Object System.Windows.Forms.CheckBox
$renameDate.Text = Tr "加日期"
$renameDate.Location = New-Object System.Drawing.Point(345, 548)
$renameDate.Size = New-Object System.Drawing.Size(90, 28)
$tabFiles.Controls.Add($renameDate)
$btn = Add-Button $tabFiles "重命名预览" 445 542 140
$btn.Add_Click({ Show-Plan (Get-RenamePlan $folderBox.Text $renamePrefix.Text $renameDate.Checked) "重命名预览" })
$btn = Add-Button $tabFiles "确认重命名" 595 542 140
$btn.Add_Click({ Apply-PlanWithConfirm (Get-RenamePlan $folderBox.Text $renamePrefix.Text $renameDate.Checked) "批量重命名" })

Add-Label $tabFiles "按文件名搜索" 12 596 130 | Out-Null
$fileSearch = Add-TextBox $tabFiles 145 592 240 32
$btn = Add-Button $tabFiles "搜索" 395 590 100
$btn.Add_Click({
    $query = $fileSearch.Text.Trim()
    if (-not $query) { Show-Message "先输入文件名关键词。"; return }
    $results = @(Get-Files $folderBox.Text $true | Where-Object { $_.Name -like "*$query*" } | Select-Object -First 200)
    if ($results.Count -eq 0) { $fileBox.Text = Tr "没找到名字里带「$query」的文件。" }
    else { $fileBox.Text = (@("找到 $($results.Count) 个文件：", "") + @($results | ForEach-Object { "$($_.Name)｜$(Format-Size $_.Length)`r`n  $($_.FullName)" })) -join "`r`n" }
})
$btn = Add-Button $tabFiles "90天旧文件" 505 590 140
$btn.Add_Click({
    $cutoff = (Get-Date).AddDays(-90)
    $results = @(Get-Files $folderBox.Text $true | Where-Object { $_.LastWriteTime -lt $cutoff } | Sort-Object Length -Descending | Select-Object -First 100)
    if ($results.Count -eq 0) { $fileBox.Text = Tr "没有超过 90 天没改过的文件。" }
    else { $fileBox.Text = (@("超过 90 天没改过的文件（只列出来，不删除）：", "") + @($results | ForEach-Object { "$($_.Name)｜$(Format-Size $_.Length)｜$($_.LastWriteTime.ToString('yyyy-MM-dd'))`r`n  $($_.FullName)" })) -join "`r`n" }
})
$btn = Add-Button $tabFiles "空文件夹" 655 590 120
$btn.Add_Click({
    $empty = @(Get-ChildItem -LiteralPath $folderBox.Text -Directory -Recurse -Force -ErrorAction SilentlyContinue | Where-Object { @(Get-ChildItem -LiteralPath $_.FullName -Force -ErrorAction SilentlyContinue).Count -eq 0 } | Select-Object -First 100)
    if ($empty.Count -eq 0) { $fileBox.Text = Tr "没有空文件夹。" }
    else { $fileBox.Text = (@("空文件夹（只列出来，不删除）：", "") + @($empty | ForEach-Object { $_.FullName })) -join "`r`n" }
})


# 3. 待办专注
$tabFocus = New-Tab "待办专注"
Add-Label $tabFocus "专注分钟" 12 16 90 | Out-Null
$timerMinutes = New-Object System.Windows.Forms.NumericUpDown
$timerMinutes.Minimum = 5
$timerMinutes.Maximum = 120
$timerMinutes.Increment = 5
$timerMinutes.Value = [int]$script:Data.timerMinutes
$timerMinutes.Location = New-Object System.Drawing.Point(105, 12)
$timerMinutes.Size = New-Object System.Drawing.Size(70, 32)
$tabFocus.Controls.Add($timerMinutes)
$timerLabel = Add-Label $tabFocus "25:00" 200 4 150
$timerLabel.Font = New-Object System.Drawing.Font("Microsoft YaHei UI", 28, [System.Drawing.FontStyle]::Bold)
$timerLabel.Size = New-Object System.Drawing.Size(170, 46)
$focusTodayLabel = Add-Label $tabFocus "" 370 18 220
$script:TimerSeconds = [int]$timerMinutes.Value * 60
$script:TimerTotalMinutes = [int]$timerMinutes.Value
$focusTimer = New-Object System.Windows.Forms.Timer
$focusTimer.Interval = 1000

function Draw-Timer {
    $minutes = [int][math]::Floor($script:TimerSeconds / 60)
    $seconds = [int]($script:TimerSeconds % 60)
    $timerLabel.Text = "{0:D2}:{1:D2}" -f $minutes, $seconds
}

function Refresh-FocusToday {
    $today = Get-Date -Format "yyyy-MM-dd"
    $minutes = ($script:Data.focusLogs | Where-Object { $_.date -eq $today } | Measure-Object minutes -Sum).Sum
    if ($null -eq $minutes) { $minutes = 0 }
    $focusTodayLabel.Text = Tr "今日专注：$minutes 分钟"
}

$focusTimer.Add_Tick({
    $script:TimerSeconds--
    Draw-Timer
    if ($script:TimerSeconds -le 0) {
        $focusTimer.Stop()
        $script:Data.focusLogs = @($script:Data.focusLogs) + [pscustomobject]@{ date = (Get-Date -Format "yyyy-MM-dd"); minutes = $script:TimerTotalMinutes }
        Save-Data
        Refresh-FocusToday
        Show-Message "$script:TimerTotalMinutes 分钟完成，休息一下眼睛。" "时间到"
    }
})
$btn = Add-Button $tabFocus "开始专注" 12 58 120
$btn.Add_Click({
    if ($script:TimerSeconds -le 0) {
        $script:TimerTotalMinutes = [int]$timerMinutes.Value
        $script:TimerSeconds = $script:TimerTotalMinutes * 60
    }
    $focusTimer.Start()
})
$btn = Add-Button $tabFocus "暂停" 142 58 100
$btn.Add_Click({ $focusTimer.Stop() })
$btn = Add-Button $tabFocus "重置计时" 252 58 120
$btn.Add_Click({
    $focusTimer.Stop()
    $script:TimerTotalMinutes = [int]$timerMinutes.Value
    $script:TimerSeconds = $script:TimerTotalMinutes * 60
    $script:Data.timerMinutes = $script:TimerTotalMinutes
    Save-Data
    Draw-Timer
})

Add-Label $tabFocus "待办（双击切换完成）" 12 108 260 | Out-Null
$taskList = Add-ListBox $tabFocus 12 138 990 170
$taskInput = Add-TextBox $tabFocus 12 318 560 32
$taskPriority = New-Object System.Windows.Forms.ComboBox
$taskPriority.Items.AddRange(@((Tr "高"), (Tr "中"), (Tr "低")))
$taskPriority.SelectedIndex = 1
$taskPriority.DropDownStyle = "DropDownList"
$taskPriority.Location = New-Object System.Drawing.Point(582, 318)
$taskPriority.Size = New-Object System.Drawing.Size(80, 32)
$tabFocus.Controls.Add($taskPriority)
Add-Label $tabFocus "截止" 672 322 50 | Out-Null
$taskDue = Add-TextBox $tabFocus 725 318 130 32

function Refresh-Tasks {
    $taskList.Items.Clear()
    $today = Get-Date -Format "yyyy-MM-dd"
    foreach ($task in @($script:Data.tasks)) {
        $due = ""
        if ($task.due) { $due = "｜截止 $($task.due)" }
        $overdue = ""
        if ($task.due -and $task.due -lt $today -and -not $task.done) { $overdue = "｜已逾期" }
        $mark = if ($task.done) { "✅" } else { "⬜" }
        $taskList.Items.Add("$mark [$($task.priority)] $($task.text)$due$overdue") | Out-Null
    }
    Refresh-FocusToday
}

$btn = Add-Button $tabFocus "加待办" 865 316 110
$btn.Add_Click({
    $text = $taskInput.Text.Trim()
    $due = $taskDue.Text.Trim()
    if (-not $text) { return }
    if ($due) {
        try { [datetime]::ParseExact($due, "yyyy-MM-dd", $null) | Out-Null }
        catch { Show-Message "截止日期填 2026-12-31 这种格式，或留空。"; return }
    }
    $script:Data.tasks = @($script:Data.tasks) + [pscustomobject]@{ text = $text; done = $false; priority = (Untr $taskPriority.Text); due = $due }
    Save-Data
    $taskInput.Text = ""
    $taskDue.Text = ""
    Refresh-Tasks
})
$taskList.Add_DoubleClick({
    $index = $taskList.SelectedIndex
    if ($index -ge 0) {
        $script:Data.tasks[$index].done = -not $script:Data.tasks[$index].done
        Save-Data
        Refresh-Tasks
    }
})
$btn = Add-Button $tabFocus "删除选中待办" 12 360 160
$btn.Add_Click({
    $index = $taskList.SelectedIndex
    if ($index -ge 0 -and (Confirm-Action "确定删除这条待办吗？")) {
        $tasks = @($script:Data.tasks)
        $script:Data.tasks = @($tasks | Where-Object { $_ -ne $tasks[$index] })
        Save-Data
        Refresh-Tasks
    }
})
$btn = Add-Button $tabFocus "重置今日待办" 182 360 160
$btn.Add_Click({
    foreach ($task in @($script:Data.tasks)) { $task.done = $false }
    $script:Data.lastTaskDate = Get-Date -Format "yyyy-MM-dd"
    Save-Data
    Refresh-Tasks
})

Add-Label $tabFocus "提醒（14:30；程序开着时弹窗）" 12 412 320 | Out-Null
$reminderTime = Add-TextBox $tabFocus 12 442 90 32
$reminderText = Add-TextBox $tabFocus 112 442 520 32
$reminderRepeat = New-Object System.Windows.Forms.ComboBox
$reminderRepeat.Items.AddRange(@((Tr "每天"), (Tr "工作日"), (Tr "只提醒一次")))
$reminderRepeat.SelectedIndex = 0
$reminderRepeat.DropDownStyle = "DropDownList"
$reminderRepeat.Location = New-Object System.Drawing.Point(642, 442)
$reminderRepeat.Size = New-Object System.Drawing.Size(140, 32)
$tabFocus.Controls.Add($reminderRepeat)
$reminderList = Add-ListBox $tabFocus 12 484 990 90

function Refresh-Reminders {
    $reminderList.Items.Clear()
    foreach ($item in @($script:Data.reminders)) {
        $reminderList.Items.Add("$($item.time) [$($item.repeat)] $($item.text)") | Out-Null
    }
}

$btn = Add-Button $tabFocus "加提醒" 792 440 110
$btn.Add_Click({
    $time = $reminderTime.Text.Trim()
    $text = $reminderText.Text.Trim()
    if ($time -notmatch "^([01]\d|2[0-3]):[0-5]\d$" -or -not $text) {
        Show-Message "时间填 14:30 这种格式，内容不能为空。"
        return
    }
    $script:Data.reminders = @($script:Data.reminders) + [pscustomobject]@{ time = $time; text = $text; repeat = (Untr $reminderRepeat.Text); firedDate = "" }
    Save-Data
    $reminderText.Text = ""
    Refresh-Reminders
})
$btn = Add-Button $tabFocus "删除选中提醒" 12 584 160
$btn.Add_Click({
    $index = $reminderList.SelectedIndex
    if ($index -ge 0) {
        $items = @($script:Data.reminders)
        $script:Data.reminders = @($items | Where-Object { $_ -ne $items[$index] })
        Save-Data
        Refresh-Reminders
    }
})
Add-Label $tabFocus "随手记" 190 588 80 | Out-Null
$notesBox = Add-TextBox $tabFocus 270 584 590 70 $true
$notesBox.Text = $script:Data.notes
$btn = Add-Button $tabFocus "保存随手记" 870 584 130
$btn.Add_Click({
    $script:Data.notes = $notesBox.Text
    Save-Data
    Set-Status ("随手记已保存")
})

$reminderTimer = New-Object System.Windows.Forms.Timer
$reminderTimer.Interval = 30000
$reminderTimer.Add_Tick({
    $now = Get-Date
    $changed = $false
    foreach ($item in @($script:Data.reminders)) {
        if ($item.time -ne $now.ToString("HH:mm")) { continue }
        if ($item.firedDate -eq $now.ToString("yyyy-MM-dd")) { continue }
        if ($item.repeat -eq "工作日" -and $now.DayOfWeek -in @("Saturday", "Sunday")) { continue }
        if ($item.repeat -eq "只提醒一次" -and $item.firedDate) { continue }
        $item.firedDate = $now.ToString("yyyy-MM-dd")
        $changed = $true
        $result = [System.Windows.Forms.MessageBox]::Show($item.text + "`r`n`r`n点「是」10分钟后再提醒，点「否」知道了。", "提醒", "YesNo")
        if ($result -eq "Yes") {
            $item.time = $now.AddMinutes(10).ToString("HH:mm")
            $item.firedDate = ""
            Refresh-Reminders
        }
    }
    if ($changed) { Save-Data }
})
$reminderTimer.Start()

# 4. 剪贴板与文本
$tabText = New-Tab "剪贴板与文本"
Add-Label $tabText "把文字粘贴到上面，或点「读取剪贴板」。" 12 12 500 | Out-Null
$inputBox = Add-TextBox $tabText 12 44 990 190 $true
$outputBox = Add-TextBox $tabText 12 286 990 190 $true

function Set-Output([string]$Text) {
    $outputBox.Text = $Text
    $lines = @($Text -split "`r?`n").Count
    if (-not $Text) { $lines = 0 }
    Set-Status ("结果：$($Text.Length) 字符｜$lines 行")
}

$btn = Add-Button $tabText "读取剪贴板" 12 242 140
$btn.Add_Click({
    $text = [System.Windows.Forms.Clipboard]::GetText()
    if (-not $text) { Show-Message "剪贴板里没有可读取的文字。"; return }
    $inputBox.Text = $text
    $history = @($script:Data.clipboardHistory | Where-Object { $_.text -ne $text })
    $script:Data.clipboardHistory = @([pscustomobject]@{ text = $text; pinned = $false; time = (Get-Date -Format "yyyy-MM-dd HH:mm") }) + $history | Select-Object -First 50
    Save-Data
    Refresh-ClipboardHistory
})
$btn = Add-Button $tabText "复制结果" 162 242 120
$btn.Add_Click({
    if ($outputBox.Text) { [System.Windows.Forms.Clipboard]::SetText($outputBox.Text) }
    Set-Status ("结果已复制到剪贴板")
})

$textActions = @(
    @("去空行", { (($inputBox.Text -split "`r?`n" | ForEach-Object { $_.Trim() } | Where-Object { $_ }) -join "`r`n") }),
    @("删重复行", {
        $seen = @{}
        $out = @()
        foreach ($line in ($inputBox.Text -split "`r?`n")) {
            $key = $line.Trim()
            if ($key -and -not $seen.ContainsKey($key)) { $seen[$key] = $true; $out += $line }
        }
        $out -join "`r`n"
    }),
    @("合并一行", { ($inputBox.Text -replace "\s+", " ").Trim() }),
    @("转大写", { $inputBox.Text.ToUpperInvariant() }),
    @("转小写", { $inputBox.Text.ToLowerInvariant() }),
    @("格式化 JSON", { ($inputBox.Text | ConvertFrom-Json | ConvertTo-Json -Depth 20) }),
    @("提取链接", { ([regex]::Matches($inputBox.Text, "https?://[^\s<>'""]+") | ForEach-Object { $_.Value } | Select-Object -Unique) -join "`r`n" }),
    @("提取邮箱手机", {
        $emails = [regex]::Matches($inputBox.Text, "[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}") | ForEach-Object { $_.Value }
        $phones = [regex]::Matches($inputBox.Text, "(?<!\d)(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{2,4}\)?[\s-]?)?\d{3,4}[\s-]?\d{4}(?!\d)|(?<!\d)1[3-9]\d{9}(?!\d)") | ForEach-Object { $_.Value }
        (@($emails) + @($phones) | Select-Object -Unique) -join "`r`n"
    })
)
$x = 12
foreach ($action in $textActions) {
    $button = Add-Button $tabText (Tr $action[0]) $x 486 112
    $scriptBlock = $action[1]
    $button.Add_Click({
        try { Set-Output (& $scriptBlock) }
        catch { Show-Message $_.Exception.Message "处理失败" }
    }.GetNewClosure())
    $x += 118
}

Add-Label $tabText "强密码长度" 12 536 100 | Out-Null
$passwordLength = New-Object System.Windows.Forms.NumericUpDown
$passwordLength.Minimum = 8
$passwordLength.Maximum = 64
$passwordLength.Value = 16
$passwordLength.Location = New-Object System.Drawing.Point(115, 532)
$passwordLength.Size = New-Object System.Drawing.Size(70, 32)
$tabText.Controls.Add($passwordLength)
$btn = Add-Button $tabText "生成强密码" 195 530 140
$btn.Add_Click({
    $chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#$%^&*_-"
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    do {
        $bytes = New-Object byte[] ([int]$passwordLength.Value)
        $rng.GetBytes($bytes)
        $password = -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })
    } while (-not ($password -cmatch "[a-z]" -and $password -cmatch "[A-Z]" -and $password -match "\d" -and $password -match "[!@#$%^&*_-]"))
    Set-Output $password
})
Add-Label $tabText "剪贴板记录（双击载入）" 360 536 220 | Out-Null
$clipboardList = Add-ListBox $tabText 12 568 990 90

function Refresh-ClipboardHistory {
    $clipboardList.Items.Clear()
    foreach ($item in @($script:Data.clipboardHistory)) {
        $preview = ($item.text -replace "`r?`n", " ")
        if ($preview.Length -gt 90) { $preview = $preview.Substring(0, 90) }
        $clipboardList.Items.Add("$($item.time) $preview") | Out-Null
    }
}
$clipboardList.Add_DoubleClick({
    $index = $clipboardList.SelectedIndex
    if ($index -ge 0) { $inputBox.Text = $script:Data.clipboardHistory[$index].text }
})
$btn = Add-Button $tabText "清空记录" 870 530 130
$btn.Add_Click({
    if (Confirm-Action "确定清空 DayDesk 里的剪贴板记录吗？") {
        $script:Data.clipboardHistory = @()
        Save-Data
        Refresh-ClipboardHistory
    }
})


# 5. 电脑维护
$tabMaint = New-Tab "电脑维护"
function Set-SpacedText($Box, [string]$Text) {
    $lines = @($Text -split "`r?`n" | Where-Object { $_.Trim() -ne "" })
    $Box.Text = Tr ($lines -join "`r`n`r`n")
    $Box.SelectionStart = 0
    $Box.ScrollToCaret()
}
$maintBox = Add-TextBox $tabMaint 12 58 990 430 $true
$maintBox.ReadOnly = $true
$maintBox.Text = Tr "这里只检查和打开系统页面，不自动删除文件、不改注册表。`r`n先看哪里占空间，再决定要不要清理。"
$btn = Add-Button $tabMaint "看哪里占空间" 12 12 150
$btn.Add_Click({
    Set-Status ("正在统计空间……")
    $form.Refresh()
    $candidates = @(
        @("下载文件夹", $script:Data.downloads),
        @("桌面", $script:Data.desktop),
        @("文档", (Join-Path $env:USERPROFILE "Documents")),
        @("图片", (Join-Path $env:USERPROFILE "Pictures")),
        @("临时文件", $env:TEMP)
    )
    $lines = @("常见占空间位置（只统计，不删除）：", "")
    foreach ($item in $candidates) {
        $files = Get-Files $item[1] $true
        $size = ($files | Measure-Object Length -Sum).Sum
        if ($null -eq $size) { $size = 0 }
        $lines += "$($item[0])：$($files.Count) 个文件，$(Format-Size $size)"
        $lines += "  $($item[1])"
    }
    $lines += ""
    $lines += "建议：先看下载文件夹和桌面，再用 Windows「设置 -> 系统 -> 存储」清理临时文件。"
    Set-SpacedText $maintBox ($lines -join "`r`n")
    Set-Status ("空间统计完成")
})
$btn = Add-Button $tabMaint "看所有磁盘" 172 12 140
$btn.Add_Click({
    $lines = @("磁盘空间：", "")
    Get-PSDrive -PSProvider FileSystem | ForEach-Object {
        $lines += "$($_.Root) 剩余 $(Format-Size $_.Free)，已用 $(Format-Size $_.Used)"
    }
    Set-SpacedText $maintBox ($lines -join "`r`n")
})
$btn = Add-Button $tabMaint "看开机启动项" 322 12 160
$btn.Add_Click({
    $lines = @("开机启动项（只读列表，不在这里修改）：", "")
    foreach ($path in @("HKCU:\Software\Microsoft\Windows\CurrentVersion\Run", "HKLM:\Software\Microsoft\Windows\CurrentVersion\Run")) {
        if (Test-Path $path) {
            $props = Get-ItemProperty $path
            foreach ($prop in $props.PSObject.Properties) {
                if ($prop.Name -notlike "PS*") { $lines += "- $($prop.Name)`r`n  $($prop.Value)" }
            }
        }
    }
    $lines += ""
    $lines += "要关闭启动项：按 Ctrl+Shift+Esc 打开任务管理器 -> 启动应用。"
    Set-SpacedText $maintBox ($lines -join "`r`n")
})
$btn = Add-Button $tabMaint "占用内存的程序" 492 12 180
$btn.Add_Click({
    $lines = @("占用内存较多的程序（只读，不在这里结束进程）：", "")
    Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 15 | ForEach-Object {
        $lines += "$($_.ProcessName)｜PID $($_.Id)｜$(Format-Size $_.WorkingSet64)"
    }
    Set-SpacedText $maintBox ($lines -join "`r`n")
})
$btn = Add-Button $tabMaint "已安装软件" 682 12 140
$btn.Add_Click({
    $win = New-Object System.Windows.Forms.Form
    $win.Text = Tr "已安装软件"
    $win.Size = New-Object System.Drawing.Size(780, 580)
    $win.StartPosition = "CenterParent"
    $win.BackColor = [System.Drawing.ColorTranslator]::FromHtml("#F2F5F9")
    $win.Font = New-Object System.Drawing.Font("Microsoft YaHei UI", 10.5)
    $searchLabel = New-Object System.Windows.Forms.Label
    $searchLabel.Text = Tr "搜索软件"
    $searchLabel.Location = New-Object System.Drawing.Point(12, 14)
    $searchLabel.Size = New-Object System.Drawing.Size(90, 26)
    $win.Controls.Add($searchLabel)
    $searchBox = New-Object System.Windows.Forms.TextBox
    $searchBox.Location = New-Object System.Drawing.Point(105, 12)
    $searchBox.Size = New-Object System.Drawing.Size(360, 34)
    $searchBox.BorderStyle = "FixedSingle"
    $searchBox.Font = New-Object System.Drawing.Font("Microsoft YaHei UI", 11)
    $win.Controls.Add($searchBox)
    $appList = New-Object System.Windows.Forms.ListBox
    $appList.Location = New-Object System.Drawing.Point(12, 52)
    $appList.Size = New-Object System.Drawing.Size(740, 360)
    $appList.SelectionMode = "MultiExtended"
    $appList.ItemHeight = 36
    $appList.IntegralHeight = $false
    $appList.BorderStyle = "FixedSingle"
    $appList.Font = New-Object System.Drawing.Font("Microsoft YaHei UI", 11)
    $appList.ForeColor = [System.Drawing.ColorTranslator]::FromHtml("#1D2939")
    $win.Controls.Add($appList)
    $infoLabel = New-Object System.Windows.Forms.Label
    $infoLabel.Location = New-Object System.Drawing.Point(12, 420)
    $infoLabel.Size = New-Object System.Drawing.Size(740, 52)
    $infoLabel.ForeColor = [System.Drawing.ColorTranslator]::FromHtml("#475467")
    $win.Controls.Add($infoLabel)
    $script:UninstallApps = @()
    $script:UninstallShown = @()
    $script:UninstallLeftovers = @()

    $refreshList = {
        $apps = @()
        foreach ($path in @(
            "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*",
            "HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*",
            "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*"
        )) {
            $apps += @(Get-ItemProperty $path -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName } | ForEach-Object {
                [pscustomobject]@{
                    Name = $_.DisplayName
                    Version = $_.DisplayVersion
                    Publisher = $_.Publisher
                    InstallLocation = $_.InstallLocation
                    UninstallString = $_.UninstallString
                }
            })
        }
        $script:UninstallApps = @($apps | Sort-Object Name -Unique)
        $query = $searchBox.Text.Trim().ToLowerInvariant()
        $script:UninstallShown = @($script:UninstallApps | Where-Object { -not $query -or $_.Name.ToLowerInvariant().Contains($query) -or ($_.Publisher -and $_.Publisher.ToLowerInvariant().Contains($query)) })
        $script:UninstallLeftovers = @()
        $appList.Items.Clear()
        foreach ($app in $script:UninstallShown) {
            $label = $app.Name
            if ($app.Version) { $label += "  $($app.Version)" }
            if ($app.Publisher) { $label += "  |  $($app.Publisher)" }
            [void]$appList.Items.Add($label)
        }
        $infoLabel.Text = Tr "已安装软件共 $($script:UninstallShown.Count) 个。选中后点「卸载选中软件」，卸载完再点「扫描残留」。"
    }
    $getSelectedApp = {
        if ($appList.SelectedIndex -lt 0 -or $appList.SelectedIndex -ge $script:UninstallShown.Count) {
            Show-Message "先在列表里选中一个软件。"
            return $null
        }
        return $script:UninstallShown[$appList.SelectedIndex]
    }

    $buttons = @(
        @("卸载选中软件", {
            $app = & $getSelectedApp
            if (-not $app) { return }
            if (-not $app.UninstallString) { Show-Message "这个软件没有登记卸载命令，请用 Windows 设置卸载。"; return }
            if (-not (Confirm-Action "确定卸载「$($app.Name)」吗？`r`n`r`n将运行它自己的卸载程序：`r`n$($app.UninstallString)")) { return }
            $command = $app.UninstallString -replace "(?i)(msiexec(?:\.exe)?\s+)/I", '$1/X'
            Start-Process -FilePath "cmd.exe" -ArgumentList "/c", $command
            $infoLabel.Text = Tr "已启动「$($app.Name)」的卸载程序，请按卸载窗口操作。完成后回来点「扫描残留」。"
        }),
        @("扫描残留", {
            $app = & $getSelectedApp
            if (-not $app) { return }
            $candidates = @()
            if ($app.InstallLocation -and (Test-Path -LiteralPath $app.InstallLocation)) { $candidates += $app.InstallLocation }
            foreach ($root in @($env:APPDATA, $env:LOCALAPPDATA, $env:ProgramData)) {
                if (-not $root) { continue }
                foreach ($name in @($app.Name, $app.Publisher)) {
                    if (-not $name) { continue }
                    Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -like "*$name*" } | ForEach-Object {
                        if ($candidates -notcontains $_.FullName) { $candidates += $_.FullName }
                    }
                }
            }
            $script:UninstallLeftovers = @($candidates | Select-Object -First 50)
            $script:UninstallShown = @()
            $appList.Items.Clear()
            foreach ($path in $script:UninstallLeftovers) { [void]$appList.Items.Add($path) }
            if ($script:UninstallLeftovers.Count -gt 0) {
                $infoLabel.Text = Tr "找到 $($script:UninstallLeftovers.Count) 个疑似残留。确认不要了再选中点「删除选中残留」；点「刷新列表」回到软件列表。"
            } else {
                $infoLabel.Text = Tr "没找到明显残留。点「刷新列表」回到软件列表。"
            }
        }),
        @("删除选中残留", {
            if ($script:UninstallLeftovers.Count -eq 0 -or $appList.SelectedIndices.Count -eq 0) {
                Show-Message "先扫描残留，再选中要删除的项。"
                return
            }
            $paths = @($appList.SelectedIndices | ForEach-Object { $script:UninstallLeftovers[$_] })
            if (-not (Confirm-Action ("确定删除选中的残留文件夹吗？删了不能恢复。`r`n`r`n" + ($paths -join "`r`n")))) { return }
            $allowedRoots = @($env:APPDATA, $env:LOCALAPPDATA, $env:ProgramData, $env:ProgramFiles, ${env:ProgramFiles(x86)}) | Where-Object { $_ }
            $deleted = 0
            $skipped = 0
            foreach ($path in $paths) {
                $full = [System.IO.Path]::GetFullPath($path)
                $allowed = $false
                foreach ($root in $allowedRoots) {
                    if ($full.StartsWith([System.IO.Path]::GetFullPath($root) + "\", [System.StringComparison]::OrdinalIgnoreCase)) { $allowed = $true }
                }
                if (-not $allowed) { $skipped++; continue }
                try {
                    Remove-Item -LiteralPath $full -Recurse -Force -ErrorAction Stop
                    $deleted++
                } catch { $skipped++ }
            }
            $infoLabel.Text = Tr "已删除 $deleted 个残留项。跳过 $skipped 个（不在安全目录内或删不掉，可能需要管理员权限）。"
            & $refreshList
        }),
        @("打开安装文件夹", {
            $app = & $getSelectedApp
            if (-not $app) { return }
            if ($app.InstallLocation) { $infoLabel.Text = Tr (Open-Target $app.InstallLocation) }
            else { $infoLabel.Text = Tr "这个软件没有登记安装文件夹。" }
        }),
        @("刷新列表", { & $refreshList })
    )
    $x = 12
    foreach ($item in $buttons) {
        $button = New-Object System.Windows.Forms.Button
        $button.Text = Tr $item[0]
        $button.Location = New-Object System.Drawing.Point($x, 482)
        $button.Size = New-Object System.Drawing.Size(140, 36)
        $button.Add_Click($item[1])
        $win.Controls.Add($button)
        $x += 148
    }
    $searchBox.Add_TextChanged({ & $refreshList })
    & $refreshList
    [void]$win.ShowDialog($form)
})
$btn = Add-Button $tabMaint "打开存储设置" 832 12 160
$btn.Add_Click({ Set-Status (Open-Target "ms-settings:storagesense") })

Add-Label $tabMaint "Ping 地址" 12 504 90 | Out-Null
$pingBox = Add-TextBox $tabMaint 105 500 220 32
$pingBox.Text = "1.1.1.1"
$btn = Add-Button $tabMaint "开始 Ping" 335 498 120
$btn.Add_Click({
    $hostName = $pingBox.Text.Trim()
    if ($hostName -notmatch "^[A-Za-z0-9_.-]+$") { Show-Message "地址格式不对，只填域名或 IP。"; return }
    Set-SpacedText $maintBox (ping.exe -n 4 $hostName | Out-String)
})
Add-Label $tabMaint "定时关机分钟" 12 552 130 | Out-Null
$shutdownMinutes = New-Object System.Windows.Forms.NumericUpDown
$shutdownMinutes.Minimum = 1
$shutdownMinutes.Maximum = 1440
$shutdownMinutes.Value = 30
$shutdownMinutes.Location = New-Object System.Drawing.Point(145, 548)
$shutdownMinutes.Size = New-Object System.Drawing.Size(80, 32)
$tabMaint.Controls.Add($shutdownMinutes)
$btn = Add-Button $tabMaint "定时关机" 235 546 120
$btn.Add_Click({
    if (Confirm-Action "确定设置 $($shutdownMinutes.Value) 分钟后关机吗？请先保存文件。") {
        shutdown.exe /s /t ([int]$shutdownMinutes.Value * 60)
        $maintBox.Text = Tr "已设置 $($shutdownMinutes.Value) 分钟后关机。后悔了点「取消定时关机」。"
    }
})
$btn = Add-Button $tabMaint "定时重启" 365 546 120
$btn.Add_Click({
    if (Confirm-Action "确定设置 $($shutdownMinutes.Value) 分钟后重启吗？请先保存文件。") {
        shutdown.exe /r /t ([int]$shutdownMinutes.Value * 60)
        $maintBox.Text = Tr "已设置 $($shutdownMinutes.Value) 分钟后重启。"
    }
})
$btn = Add-Button $tabMaint "取消定时关机" 495 546 160
$btn.Add_Click({
    shutdown.exe /a
    $maintBox.Text = Tr "已尝试取消定时关机/重启。"
})

# 6. 快捷启动与备份
$tabQuick = New-Tab "快捷启动与备份"
Add-Label $tabQuick "常用文件夹、程序和网址（双击打开）" 12 12 420 | Out-Null
$shortcutList = Add-ListBox $tabQuick 12 44 990 170
$shortcutName = Add-TextBox $tabQuick 12 224 200 32
$shortcutTarget = Add-TextBox $tabQuick 222 224 560 32

function Refresh-Shortcuts {
    $shortcutList.Items.Clear()
    foreach ($item in @($script:Data.shortcuts)) {
        $shortcutList.Items.Add("$($item.name)  ->  $($item.target)") | Out-Null
    }
}
$shortcutList.Add_DoubleClick({
    $index = $shortcutList.SelectedIndex
    if ($index -ge 0) { Set-Status (Open-Target $script:Data.shortcuts[$index].target) }
})
$btn = Add-Button $tabQuick "添加快捷方式" 792 222 160
$btn.Add_Click({
    if (-not $shortcutName.Text.Trim() -or -not $shortcutTarget.Text.Trim()) { Show-Message "名称和路径/网址都要填。"; return }
    $script:Data.shortcuts = @($script:Data.shortcuts) + [pscustomobject]@{ name = $shortcutName.Text.Trim(); target = $shortcutTarget.Text.Trim() }
    Save-Data
    $shortcutName.Text = ""
    $shortcutTarget.Text = ""
    Refresh-Shortcuts
})
$btn = Add-Button $tabQuick "打开选中项" 12 266 140
$btn.Add_Click({
    $index = $shortcutList.SelectedIndex
    if ($index -ge 0) { Set-Status (Open-Target $script:Data.shortcuts[$index].target) }
})
$btn = Add-Button $tabQuick "删除选中项" 162 266 140
$btn.Add_Click({
    $index = $shortcutList.SelectedIndex
    if ($index -ge 0 -and (Confirm-Action "只删除快捷方式，不删除原文件。确定吗？")) {
        $items = @($script:Data.shortcuts)
        $script:Data.shortcuts = @($items | Where-Object { $_ -ne $items[$index] })
        Save-Data
        Refresh-Shortcuts
    }
})

Add-Label $tabQuick "简单备份：只复制新增/改过的文件，不删除旧备份" 12 322 560 | Out-Null
Add-Label $tabQuick "要备份的文件夹" 12 358 150 | Out-Null
$backupSource = Add-TextBox $tabQuick 165 354 650 32
$backupSource.Text = $script:Data.backupSource
$btn = Add-Button $tabQuick "选择" 825 352 110
$btn.Add_Click({
    $dialog = New-Object System.Windows.Forms.FolderBrowserDialog
    if ($dialog.ShowDialog() -eq "OK") { $backupSource.Text = $dialog.SelectedPath }
})
Add-Label $tabQuick "备份到哪里" 12 400 150 | Out-Null
$backupDest = Add-TextBox $tabQuick 165 396 650 32
$backupDest.Text = $script:Data.backupDest
$btn = Add-Button $tabQuick "选择" 825 394 110
$btn.Add_Click({
    $dialog = New-Object System.Windows.Forms.FolderBrowserDialog
    if ($dialog.ShowDialog() -eq "OK") { $backupDest.Text = $dialog.SelectedPath }
})
$backupLabel = Add-Label $tabQuick "" 12 438 500
$backupBox = Add-TextBox $tabQuick 12 520 990 120 $true
$backupBox.ReadOnly = $true

function Refresh-BackupLabel {
    $last = $script:Data.lastBackupAt
    if (-not $last) { $last = "还没备份过" }
    $backupLabel.Text = Tr "上次备份：$last"
}
function Save-BackupConfig {
    $script:Data.backupSource = $backupSource.Text
    $script:Data.backupDest = $backupDest.Text
    Save-Data
}
$btn = Add-Button $tabQuick "备份预览" 12 472 130
$btn.Add_Click({
    Save-BackupConfig
    if (-not $backupDest.Text.Trim()) { Show-Message "先选备份位置，最好是移动硬盘或另一个磁盘。"; return }
    $plan = @(Get-BackupPlan $backupSource.Text $backupDest.Text)
    $size = ($plan | Measure-Object size -Sum).Sum
    if ($null -eq $size) { $size = 0 }
    $backupBox.Text = (@("需要复制 $($plan.Count) 个文件，共 $(Format-Size $size)。") + @($plan | Select-Object -First 50 | ForEach-Object { Split-Path $_.src -Leaf })) -join "`r`n"
})
$btn = Add-Button $tabQuick "确认备份" 152 472 130
$btn.Add_Click({
    Save-BackupConfig
    $plan = @(Get-BackupPlan $backupSource.Text $backupDest.Text)
    if ($plan.Count -eq 0) { Show-Message "没有需要复制的新文件。"; return }
    if (-not (Confirm-Action "确定复制 $($plan.Count) 个文件到备份文件夹吗？不会删除任何文件。")) { return }
    $result = Apply-Backup $plan
    $script:Data.lastBackupAt = Get-Date -Format "yyyy-MM-dd HH:mm"
    Save-Data
    Refresh-BackupLabel
    $backupBox.Text = Tr "备份完成：复制 $($result.copied) 个文件，共 $(Format-Size $result.size)。"
})
$btn = Add-Button $tabQuick "检查备份" 292 472 130
$btn.Add_Click({
    Save-BackupConfig
    $ok = 0; $missing = 0; $different = 0; $examples = @()
    $sourceFull = [System.IO.Path]::GetFullPath($backupSource.Text).TrimEnd("\")
    foreach ($file in (Get-Files $backupSource.Text $true)) {
        $relative = $file.FullName.Substring($sourceFull.Length).TrimStart("\")
        $target = Join-Path $backupDest.Text $relative
        if (-not (Test-Path -LiteralPath $target)) {
            $missing++
            if ($examples.Count -lt 20) { $examples += "缺少：$relative" }
        } elseif ($file.Length -ne (Get-Item -LiteralPath $target).Length) {
            $different++
            if ($examples.Count -lt 20) { $examples += "大小不同：$relative" }
        } else { $ok++ }
    }
    $backupBox.Text = (@("备份检查：正常 $ok 个，缺少 $missing 个，大小不同 $different 个。") + $examples) -join "`r`n"
})
$btn = Add-Button $tabQuick "从备份恢复" 432 472 150
$btn.Add_Click({
    Save-BackupConfig
    $plan = @(Get-BackupPlan $backupDest.Text $backupSource.Text)
    if ($plan.Count -eq 0) { Show-Message "没有需要恢复的新文件。"; return }
    if (-not (Confirm-Action "确定把备份里的 $($plan.Count) 个文件复制回原文件夹吗？不删除现有文件。")) { return }
    $result = Apply-Backup $plan
    $backupBox.Text = Tr "恢复完成：复制 $($result.copied) 个文件，共 $(Format-Size $result.size)。"
})

# 7. 设置与数据
$tabSettings = New-Tab "设置与数据"

Add-Label $tabSettings "语言 / Language" 12 12 160 | Out-Null
$languageBox = New-Object System.Windows.Forms.ComboBox
$languageBox.Items.AddRange(@("中文", "English"))
$languageBox.SelectedIndex = if ($script:Lang -eq "en") { 1 } else { 0 }
$languageBox.DropDownStyle = "DropDownList"
$languageBox.Location = New-Object System.Drawing.Point(180, 12)
$languageBox.Size = New-Object System.Drawing.Size(140, 32)
$tabSettings.Controls.Add($languageBox)
$btn = Add-Button $tabSettings "保存语言（重启生效）" 332 12 220
$btn.Add_Click({
    $script:Data.language = if ($languageBox.SelectedIndex -eq 1) { "en" } else { "zh" }
    Save-Data
    Show-Message "语言已保存，请重启 DayDesk 生效。 / Language saved. Restart DayDesk to apply."
})
$btn = Add-Button $tabSettings "导出全部数据" 12 58 170
$btn.Add_Click({
    $dialog = New-Object System.Windows.Forms.SaveFileDialog
    $dialog.Filter = "JSON 文件 (*.json)|*.json"
    $dialog.FileName = "daydesk-data-backup.json"
    if ($dialog.ShowDialog() -eq "OK") {
        $script:Data | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $dialog.FileName -Encoding UTF8
        Set-Status ("数据已导出")
    }
})
$btn = Add-Button $tabSettings "导入数据" 192 58 140
$btn.Add_Click({
    $dialog = New-Object System.Windows.Forms.OpenFileDialog
    $dialog.Filter = "JSON 文件 (*.json)|*.json"
    if ($dialog.ShowDialog() -eq "OK") {
        if (-not (Confirm-Action "导入会替换当前数据。确定吗？建议先导出一份。")) { return }
        try {
            $imported = Get-Content -LiteralPath $dialog.FileName -Raw -Encoding UTF8 | ConvertFrom-Json
            if (-not $imported.PSObject.Properties["tasks"]) { throw "这不是 DayDesk 数据文件" }
            $script:Data = $imported
            Save-Data
            Show-Message "数据已导入，请重启 DayDesk 让全部页面刷新。"
        } catch { Show-Message $_.Exception.Message "导入失败" }
    }
})
$btn = Add-Button $tabSettings "打开数据文件夹" 342 58 180
$btn.Add_Click({ Set-Status (Open-Target $script:AppDir) })
$settingsBox = Add-TextBox $tabSettings 12 108 990 480 $true
$settingsBox.ReadOnly = $true
$settingsBox.Text = (@"
DayDesk 今日桌面 免安装版 v$script:Version

这个版本用 Windows 自带 PowerShell + WinForms，不需要 Python，不需要 PyInstaller。
双击 DayDesk-免安装版.bat 即可使用。

隐私：
- 不用账号，不上传数据；
- 待办、提醒、笔记和快捷方式只存在本机 data.json；
- 不自动删除文件，不擅自修改系统设置。

数据文件：
$script:DataFile

和 Python 版的区别：
- 免安装版：双击就用，适合大部分普通用户；
- Python 版：功能更完整，适合继续开发和打包 exe；
- 两个版本数据文件分开保存，避免互相覆盖。
"@) -replace "`r?`n", "`r`n"
$settingsBox.Text = Tr $settingsBox.Text

# 跨天重置待办
$today = Get-Date -Format "yyyy-MM-dd"
if ($script:Data.lastTaskDate -and $script:Data.lastTaskDate -ne $today) {
    foreach ($task in @($script:Data.tasks)) { $task.done = $false }
    $script:Data.lastTaskDate = $today
    Save-Data
}

Draw-Timer
Refresh-Tasks
Refresh-Reminders
Refresh-ClipboardHistory
Refresh-Shortcuts
Refresh-BackupLabel
$form.Add_Shown({ Refresh-Today })

$form.Add_FormClosing({
    $script:Data.notes = $notesBox.Text
    Save-Data
})

[void]$form.ShowDialog()
