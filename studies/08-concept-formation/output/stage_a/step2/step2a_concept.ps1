# Study 08, step 2a: concept first, then a translator that explains (STEP2_CONCEPT_DESIGN.md).
# cn      = fast-weight memory -> 8 concept slots (3 rounds, no question) -> direct answer head + grammar translator
# cn-notr = the same without the translator (concept only)
# Seeds 0 and 1, 20,000 steps, easy start, on the RX 9070 XT. Compared with the 3-read memory (L1b_fw_delta_h3).
$py = "E:\rocm-gpu\.venv\Scripts\python.exe"
$logs = "E:\alchemy-s08"
$o = "output\stage_a\step2"
Set-Location "G:\PhD-Prototype-s08\studies\08-concept-formation"
$runs = @()
foreach ($seed in "0", "1") {
    foreach ($arch in "cn", "cn-notr") {
        $runs += @{tag = "S2a_" + ($arch -replace "-", "") + "_s" + $seed; arch = $arch; seed = $seed}
    }
}
$procs = @()
foreach ($r in $runs) {
    $log = Join-Path $logs ($r.tag + ".log")
    $procs += Start-Process -FilePath $py -ArgumentList @("-B", "03_train.py", "--arch", $r.arch, "--seed", $r.seed,
        "--device", "cuda:1", "--batches", "20000", "--minutes", "600", "--threads", "2",
        "--repeat-frac", "0.5", "--easy-steps", "500",
        "--eval-every", "2000", "--tag", $r.tag) `
        -RedirectStandardOutput $log -RedirectStandardError "$log.err" -NoNewWindow -PassThru
}
$procs | Wait-Process
$a = @()
foreach ($r in $runs) { $a += @("--ckpt", (Join-Path $logs ($r.tag + ".pt")), "--arch", $r.arch) }
& $py -B 06_accuracy.py @a --out "$o\06_accuracy_2a.txt" | Out-Null
& $py -B 17_miss_depth.py @a --out "$o\17_miss_depth_2a.txt" | Out-Null
foreach ($r in $runs) {
    & $py -B 14_cube_tests.py --ckpt (Join-Path $logs ($r.tag + ".pt")) --arch $r.arch --out ("$o\14_cube_" + $r.tag + ".txt") | Out-Null
}
& $py -B 33_world_violation.py --n 2000 @a --out "$o\33_world_violation_2a.txt" | Out-Null
foreach ($r in $runs) {
    if ($r.arch -eq "cn") {
        & $py -B 36_explain_eval.py --ckpt (Join-Path $logs ($r.tag + ".pt")) --arch $r.arch --out ("$o\36_explain_" + $r.tag + ".txt") | Out-Null
    }
}
Set-Content -Path (Join-Path $logs "step2a_DONE.txt") -Value (Get-Date -Format o)
