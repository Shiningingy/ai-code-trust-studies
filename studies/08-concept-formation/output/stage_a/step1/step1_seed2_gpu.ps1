# Study 08, step 1, seed 2 on the RX 9070 XT (2026-12-24, Allen's request).
# Waits for the seed-1 CPU runs to finish, then runs fw-hebb, fw-delta and tf side by side on
# cuda:1 with the SAME step budget (4,500 batches each; seed 0 got 3,979-4,779 in 30 min on CPU).
$ErrorActionPreference = "Continue"
$py = "E:\rocm-gpu\.venv\Scripts\python.exe"
$dir = "G:\PhD-Prototype-s08\studies\08-concept-formation"
$logs = "E:\alchemy-s08"
Set-Location $dir
while (Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*--seed 1 --minutes 30*" }) {
    Start-Sleep -Seconds 20
}
$procs = @()
foreach ($arch in "fw-hebb", "fw-delta", "tf") {
    $tag = "S1_" + ($arch -replace "-", "_") + "_s2"
    $log = Join-Path $logs "$tag.log"
    $procs += Start-Process -FilePath $py -ArgumentList @("-B", "03_train.py", "--arch", $arch, "--seed", "2",
        "--device", "cuda:1", "--batches", "4500", "--minutes", "120", "--threads", "2",
        "--eval-every", "1000", "--tag", $tag) `
        -RedirectStandardOutput $log -RedirectStandardError "$log.err" -NoNewWindow -PassThru
}
$procs | Wait-Process
Set-Content -Path (Join-Path $logs "step1_DONE.txt") -Value (Get-Date -Format o)
