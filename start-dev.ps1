$ErrorActionPreference = "Stop"

Write-Host "1/4 Starting Docker infrastructure (MySQL, Redis, Zookeeper, Kafka)..."
docker compose up -d

Write-Host "2/4 Waiting for MySQL and Redis healthchecks..."
$maxRetries = 30
for ($i = 0; $i -lt $maxRetries; $i++) {
    $mysqlHealth = docker inspect --format='{{.State.Health.Status}}' banking-mysql 2>$null
    $redisHealth = docker inspect --format='{{.State.Health.Status}}' banking-redis 2>$null
    if ($mysqlHealth -eq "healthy" -and $redisHealth -eq "healthy") {
        break
    }
    Start-Sleep -Seconds 2
}

Write-Host "3/4 Starting React + Vite frontend on http://localhost:5173 ..."
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd `"$PSScriptRoot\frontend`"; npm run dev"

Write-Host "4/4 Starting all 5 FastAPI backend services..."
& "$PSScriptRoot\.venv\Scripts\python.exe" "$PSScriptRoot\run_backend.py"
