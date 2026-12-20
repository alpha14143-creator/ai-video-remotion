# Xmoto 網頁上傳（在家裡電腦執行）
# 用法：先把 webtxt.b64（檔案打包）和 webtxt.sha256（核對碼）放到 C:\xmoto-queue，再執行：
#   powershell -ExecutionPolicy Bypass -File C:\xmoto-queue\deploy-web.ps1
# 流程：解開 → 逐一核對 SHA256 → 用桌面的 upload-web-to-r2.json 當樣板做成 n8n 流程 → 上傳到 R2
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
$root = 'C:\xmoto-queue'
$d = "$root\web-deploy"
$template = 'C:\Users\User\Desktop\upload-web-to-r2.json'
if (Test-Path $d) { Remove-Item $d -Recurse -Force }
New-Item -ItemType Directory $d | Out-Null
[IO.File]::WriteAllBytes("$d\p.tar.xz", [Convert]::FromBase64String((Get-Content "$root\webtxt.b64" -Raw).Trim()))
tar -xJf "$d\p.tar.xz" -C $d
Remove-Item "$d\p.tar.xz"
# 圖片等大檔可事先放在 C:\xmoto-queue\web-extra（例如 web-extra\img\xxx.jpg），一樣會逐一核對 SHA256
if (Test-Path "$root\web-extra") { Copy-Item "$root\web-extra\*" $d -Recurse -Force }
$names = @()
foreach ($line in Get-Content "$root\webtxt.sha256") {
  if (-not $line.Trim()) { continue }
  $hash, $name = $line -split '\s+', 2
  $name = $name.Trim().TrimStart('*')
  $got = (Get-FileHash "$d\$name" -Algorithm SHA256).Hash.ToLower()
  if ($got -ne $hash.ToLower()) { Write-Output "核對失敗：$name，停止上傳"; exit 1 }
  $names += $name
}
Write-Output ("核對成功：" + ($names -join ', '))
$mime = @{ '.html'='text/html'; '.txt'='text/plain; charset=utf-8'; '.xml'='application/xml'; '.jpg'='image/jpeg'; '.jpeg'='image/jpeg'; '.png'='image/png'; '.webp'='image/webp' }
$items = foreach ($k in $names) {
  '  { name: "' + $k + '", mime: "' + $mime[[IO.Path]::GetExtension($k).ToLower()] + '", b64: "' + [Convert]::ToBase64String([IO.File]::ReadAllBytes("$d\$k")) + '" }'
}
$wf = Get-Content $template -Raw -Encoding UTF8 | ConvertFrom-Json
$node = $wf.nodes | Where-Object name -eq '準備網頁檔案'
$node.parameters.jsCode = [regex]::Replace($node.parameters.jsCode, '(?s)const FILES = \[\n.*?\n\];',
  [Text.RegularExpressions.MatchEvaluator]{ param($m) "const FILES = [`n" + ($items -join ",`n") + "`n];" })
$wf | Add-Member -NotePropertyName id -NotePropertyValue 'xmotoUploadWeb01' -Force
foreach ($n in $wf.nodes) {
  if ($n.type -eq 'n8n-nodes-base.s3') {
    $n | Add-Member -NotePropertyName credentials -NotePropertyValue ([pscustomobject]@{ s3 = [pscustomobject]@{ id='zXyaW93kVZwIs5AX'; name='S3 account' } }) -Force
  }
}
$out = "$env:TEMP\xmoto-upload-wf.json"
[IO.File]::WriteAllText($out, ($wf | ConvertTo-Json -Depth 30), (New-Object Text.UTF8Encoding $false))
$ErrorActionPreference = 'Continue'
$env:N8N_RUNNERS_BROKER_PORT = '5699'
& n8n.cmd import:workflow --input=$out 2>&1 | Select-Object -Last 1
& n8n.cmd execute --id=xmotoUploadWeb01 2>&1 | Out-Null
Write-Output "上傳結束 exit=$LASTEXITCODE（0 = 成功）"
Remove-Item $out -Force
