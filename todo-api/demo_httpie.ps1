$ErrorActionPreference = "Stop"

$Base = "http://127.0.0.1:8000"
$Suffix = Get-Date -Format "yyyyMMddHHmmss"
$Email = "demo.$Suffix@example.com"
$Password = "Str0ngPass!123"

Write-Host "`n1. POST /signup" -ForegroundColor Cyan
http --check-status --body POST "$Base/signup" name="Demo User" email="$Email" password="$Password" | Out-Host

Write-Host "`n2. POST /auth/login" -ForegroundColor Cyan
$LoginJson = http --check-status --body POST "$Base/auth/login" email="$Email" password="$Password"
$Token = ($LoginJson | ConvertFrom-Json).access_token
$Auth = "Authorization:Bearer $Token"
Write-Host "JWT acquired (length: $($Token.Length))"

Write-Host "`n3. POST /todos" -ForegroundColor Cyan
$TodoJson = http --check-status --body POST "$Base/todos" $Auth title="TLVP 2026 Project"
$TodoJson | Out-Host
$TodoId = ($TodoJson | ConvertFrom-Json).id

Write-Host "`n4. GET /todos" -ForegroundColor Cyan
http --check-status --body GET "$Base/todos" $Auth | Out-Host

Write-Host "`n5. GET /todos/$TodoId" -ForegroundColor Cyan
http --check-status --body GET "$Base/todos/$TodoId" $Auth | Out-Host

Write-Host "`n6. PUT /todos/$TodoId" -ForegroundColor Cyan
http --check-status --body PUT "$Base/todos/$TodoId" $Auth title="TLVP 2026 Project - Updated" | Out-Host

Write-Host "`n7. POST /todos/$TodoId/items" -ForegroundColor Cyan
$ItemJson = http --check-status --body POST "$Base/todos/$TodoId/items" $Auth name="Test with httpie" 'done:=false'
$ItemJson | Out-Host
$ItemId = ($ItemJson | ConvertFrom-Json).id

Write-Host "`n8. GET /todos/$TodoId/items/$ItemId" -ForegroundColor Cyan
http --check-status --body GET "$Base/todos/$TodoId/items/$ItemId" $Auth | Out-Host

Write-Host "`n9. PUT /todos/$TodoId/items/$ItemId" -ForegroundColor Cyan
http --check-status --body PUT "$Base/todos/$TodoId/items/$ItemId" $Auth name="Test with httpie (OK)" 'done:=true' | Out-Host

Write-Host "`n10. DELETE /todos/$TodoId/items/$ItemId" -ForegroundColor Cyan
http --check-status --headers DELETE "$Base/todos/$TodoId/items/$ItemId" $Auth | Select-Object -First 1 | Out-Host

Write-Host "`n11. DELETE /todos/$TodoId" -ForegroundColor Cyan
http --check-status --headers DELETE "$Base/todos/$TodoId" $Auth | Select-Object -First 1 | Out-Host

Write-Host "`n12. POST /auth/logout" -ForegroundColor Cyan
http --check-status --headers POST "$Base/auth/logout" $Auth | Select-Object -First 1 | Out-Host

Write-Host "`n13. Verify revoked JWT is rejected (expected 401)" -ForegroundColor Cyan
http --headers GET "$Base/todos" $Auth | Select-Object -First 1 | Out-Host
