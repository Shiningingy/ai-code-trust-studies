# Study 08, step 1: seed 1 rerun on the RX 9070 XT with the same 4,500-step budget as seed 2.
# The CPU seed-1 runs were slowed unequally by other load, and both fast-memory runs stalled at guessing level.
$py = "E:\rocm-gpu\.venv\Scripts\python.exe"
$logs = "E:\alchemy-s08"
Set-Location "G:\PhD-Prototype-s08\studies\08-concept-formation"
$procs = @()
foreach ($arch in "fw-hebb", "fw-delta", "tf") {
    $tag = "S1_" + ($arch -replace "-", "_") + "_s1g"
    $log = Join-Path $logs "$tag.log"
    $procs += Start-Process -FilePath $py -ArgumentList @("-B", "03_train.py", "--arch", $arch, "--seed", "1",
        "--device", "cuda:1", "--batches", "4500", "--minutes", "120", "--threads", "2",
        "--eval-every", "500", "--tag", $tag) `
        -RedirectStandardOutput $log -RedirectStandardError "$log.err" -NoNewWindow -PassThru
}
$procs | Wait-Process
Set-Content -Path (Join-Path $logs "step1_s1g_DONE.txt") -Value (Get-Date -Format o)
