param(
  [string]$ApiUrl = "http://127.0.0.1:8000",
  [string]$WebUrl = "http://127.0.0.1:8080",
  [string]$Email = "demo@fintrack.app",
  [string]$Password = "Demo1234!"
)

$ErrorActionPreference = "Stop"

$health = Invoke-RestMethod -Uri "$ApiUrl/health"
if ($health.status -ne "ok") { throw "Health check failed" }

$web = Invoke-WebRequest -Uri $WebUrl
if ($web.StatusCode -ne 200 -or $web.Content -notmatch "flutter") {
  throw "Frontend smoke check failed"
}

$login = Invoke-RestMethod -Uri "$ApiUrl/api/v1/auth/login" -Method Post `
  -ContentType "application/json" `
  -Body (@{ email = $Email; password = $Password } | ConvertTo-Json)

$summary = Invoke-RestMethod -Uri "$ApiUrl/api/v1/dashboard/summary" -Headers @{
  Authorization = "Bearer $($login.access_token)"
}

if ($null -eq $summary.available_balance) { throw "Dashboard summary is missing available_balance" }
Write-Output "E2E smoke passed: frontend + health + login + dashboard"
