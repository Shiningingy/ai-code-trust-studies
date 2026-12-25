# Study 08, brain-area plan step 1 (2026-12-24): fast-mapping memory vs attention.
# Per seed: fw-hebb, fw-delta and tf run together (same CPU load), 30 min each.
$ErrorActionPreference = "Continue"
$py = "E:\alchemy-s07f\venv\Scripts\python.exe"
$dir = "G:\PhD-Prototype-s08\studies\08-concept-formation"
$logs = "E:\alchemy-s08"
Set-Location $dir
foreach ($seed in 0, 1, 2) {
    $procs = @()
    foreach ($arch in "fw-hebb", "fw-delta", "tf") {
        $tag = "S1_" + ($arch -replace "-", "_") + "_s$seed"
        $log = Join-Path $logs "$tag.log"
        $procs += Start-Process -FilePath $py -ArgumentList @("-B", "03_train.py", "--arch", $arch, "--seed", "$seed",
            "--minutes", "30", "--threads", "5", "--eval-every", "1000", "--tag", $tag) `
            -RedirectStandardOutput $log -RedirectStandardError "$log.err" -NoNewWindow -PassThru
    }
    $procs | Wait-Process
}
Set-Content -Path (Join-Path $logs "step1_DONE.txt") -Value (Get-Date -Format o)
