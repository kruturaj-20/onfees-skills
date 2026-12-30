# Syncs the unified 'onfees' skill between a workspace .agents/skills/onfees folder
# and the global Antigravity skills directory (~/.gemini/config/skills/onfees).
param(
    [ValidateSet("ToGlobal", "ToWorkspace")]
    [string]$Direction = "ToGlobal",
    [string]$WorkspaceRoot = (Get-Location).Path
)

$ErrorActionPreference = "Stop"

$SkillDir = Split-Path -Parent $PSScriptRoot
$GlobalSkillPath = Join-Path $HOME ".gemini\config\skills\onfees"

if ($Direction -eq "ToGlobal") {
    if ((Resolve-Path $SkillDir).Path -eq (Resolve-Path $GlobalSkillPath -ErrorAction SilentlyContinue).Path) {
        Write-Host "Already running inside global skill path: $GlobalSkillPath"
        exit 0
    }
    New-Item -ItemType Directory -Path $GlobalSkillPath -Force | Out-Null
    Copy-Item -Path (Join-Path $SkillDir "*") -Destination $GlobalSkillPath -Recurse -Force
    Write-Host "Synced workspace onfees skill -> global: $GlobalSkillPath"
} else {
    $TargetWorkspaceSkill = Join-Path $WorkspaceRoot ".agents\skills\onfees"
    New-Item -ItemType Directory -Path $TargetWorkspaceSkill -Force | Out-Null
    Copy-Item -Path (Join-Path $GlobalSkillPath "*") -Destination $TargetWorkspaceSkill -Recurse -Force
    Write-Host "Synced global onfees skill -> workspace: $TargetWorkspaceSkill"
}
