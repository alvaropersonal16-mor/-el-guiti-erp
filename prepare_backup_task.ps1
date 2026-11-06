# Generates a DISABLED task definition. Does not register or run any task.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Python,
    [Parameter(Mandatory=$true)][string]$Database,
    [Parameter(Mandatory=$true)][string]$BackupDirectory,
    [Parameter(Mandatory=$true)][string]$OutputXml
)
$ErrorActionPreference = 'Stop'
$taskPython = (Resolve-Path -LiteralPath $Python).Path
$taskDatabase = (Resolve-Path -LiteralPath $Database).Path
$taskBackupDirectory = (Resolve-Path -LiteralPath $BackupDirectory).Path
$taskScript = Join-Path $PSScriptRoot 'storage_backup.py'
if (-not (Test-Path -LiteralPath $taskBackupDirectory -PathType Container)) { throw 'Backup directory must exist' }
$taskOutput = [System.IO.Path]::GetFullPath($OutputXml)
$taskArguments = '"{0}" backup --database "{1}" --directory "{2}" --timeout 30' -f $taskScript, $taskDatabase, $taskBackupDirectory
# Pure XML generation: never contacts Task Scheduler/CIM or requests elevation.
# Import/registration on the target server belongs to the physical installation.
$taskBoundary = (Get-Date).Date.AddDays(1).ToString('s')
$taskUser = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$taskCommandXml = [System.Security.SecurityElement]::Escape($taskPython)
$taskArgumentsXml = [System.Security.SecurityElement]::Escape($taskArguments)
$taskWorkingXml = [System.Security.SecurityElement]::Escape($PSScriptRoot)
$taskXml = @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.3" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>El Guiti T23 backup template - disabled, not installed</Description></RegistrationInfo>
  <Triggers><TimeTrigger><Enabled>true</Enabled><StartBoundary>$taskBoundary</StartBoundary><Repetition><Interval>PT5M</Interval><StopAtDurationEnd>false</StopAtDurationEnd></Repetition></TimeTrigger></Triggers>
  <Principals><Principal id="Author"><UserId>$taskUser</UserId><LogonType>S4U</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable><Enabled>false</Enabled><ExecutionTimeLimit>PT2M</ExecutionTimeLimit></Settings>
  <Actions Context="Author"><Exec><Command>$taskCommandXml</Command><Arguments>$taskArgumentsXml</Arguments><WorkingDirectory>$taskWorkingXml</WorkingDirectory></Exec></Actions>
</Task>
"@
# CreateNew refuses to overwrite an existing definition.
$taskStream = [System.IO.File]::Open($taskOutput, [System.IO.FileMode]::CreateNew)
try {
    $taskWriter = New-Object System.IO.StreamWriter($taskStream, ([System.Text.Encoding]::Unicode))
    try { $taskWriter.Write($taskXml) } finally { $taskWriter.Dispose() }
} finally { $taskStream.Dispose() }
Write-Output "Disabled template saved: $taskOutput. No task registered."
