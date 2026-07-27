param(
    [string]$TemplatePath = "",
    [string]$JsonPath = "",
    [string]$OutputPath = "",
    [switch]$Visible
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot

if ([string]::IsNullOrWhiteSpace($TemplatePath)) {
    $coverCopyName = -join @(
        [char]0x5C01,
        [char]0x9762,
        " - ",
        [char]0x526F,
        [char]0x672C,
        ".docx"
    )
    $TemplatePath = Join-Path (Join-Path $projectRoot "input") $coverCopyName
}

if ([string]::IsNullOrWhiteSpace($JsonPath)) {
    $JsonPath = Join-Path (Join-Path $projectRoot "config") "cover_data.json"
}

if ([string]::IsNullOrWhiteSpace($OutputPath)) {
    $OutputPath = Join-Path (Join-Path $projectRoot "output") "cover_filled.docx"
}

function Get-FullPath {
    param([Parameter(Mandatory = $true)][string]$Path)
    return [System.IO.Path]::GetFullPath($Path)
}

function Get-JsonStringValue {
    param(
        [Parameter(Mandatory = $true)]$Data,
        [Parameter(Mandatory = $true)][string]$Name
    )

    $property = $Data.PSObject.Properties[$Name]
    if ($null -eq $property) {
        throw "JSON field is missing: $Name"
    }

    if ($null -eq $property.Value) {
        return ""
    }

    if ($property.Value -isnot [string]) {
        throw "JSON field $Name must be a string."
    }

    return [string]$property.Value
}

$fields = @(
    "doc_no",
    "software_no",
    "version",
    "stage",
    "security_level",
    "project_name",
    "doc_name",
    "company_name",
    "drafter_name",
    "draft_date",
    "checker_name",
    "check_date",
    "reviewer_name",
    "review_date",
    "cosigner_name",
    "cosign_date",
    "std_reviewer_name",
    "std_review_date",
    "approver_name",
    "approve_date"
)

# Conservative character limits for the current cover geometry.
$maxChars = @{
    doc_no            = 12
    software_no       = 14
    version           = 10
    stage             = 3
    security_level    = 2
    project_name      = 18
    doc_name          = 10
    company_name      = 13
    drafter_name      = 6
    draft_date        = 10
    checker_name      = 6
    check_date        = 10
    reviewer_name     = 6
    review_date       = 10
    cosigner_name     = 6
    cosign_date       = 10
    std_reviewer_name = 6
    std_review_date   = 10
    approver_name     = 6
    approve_date      = 10
}

$templateFullPath = Get-FullPath -Path $TemplatePath
$jsonFullPath = Get-FullPath -Path $JsonPath
$outputFullPath = Get-FullPath -Path $OutputPath

if (-not (Test-Path -LiteralPath $templateFullPath -PathType Leaf)) {
    throw "Template file does not exist: $templateFullPath"
}

if (-not (Test-Path -LiteralPath $jsonFullPath -PathType Leaf)) {
    throw "JSON file does not exist: $jsonFullPath"
}

if ([string]::Equals($templateFullPath, $outputFullPath, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Output path must be different from the template path."
}

if (Test-Path -LiteralPath $outputFullPath) {
    $directory = [System.IO.Path]::GetDirectoryName($outputFullPath)
    $stem = [System.IO.Path]::GetFileNameWithoutExtension($outputFullPath)
    $extension = [System.IO.Path]::GetExtension($outputFullPath)
    $timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
    $outputFullPath = Join-Path $directory ($stem + "_" + $timestamp + $extension)
}

$jsonText = Get-Content -LiteralPath $jsonFullPath -Raw -Encoding UTF8
try {
    $data = $jsonText | ConvertFrom-Json
}
catch {
    throw "Invalid JSON: $($_.Exception.Message)"
}

$values = @{}
foreach ($tag in $fields) {
    $value = Get-JsonStringValue -Data $data -Name $tag

    if ($value -match "[`r`n`t]") {
        throw "Field $tag must not contain CR, LF, or TAB characters."
    }

    $limit = [int]$maxChars[$tag]
    if ($value.Length -gt $limit) {
        throw "Field $tag length $($value.Length) exceeds the configured limit $limit."
    }

    $values[$tag] = $value
}

Copy-Item -LiteralPath $templateFullPath -Destination $outputFullPath
$outputCreated = $true

$wps = $null
$document = $null
$saved = $false

try {
    $wps = New-Object -ComObject "kwps.Application"
    $wps.Visible = $Visible.IsPresent
    $wps.DisplayAlerts = 0

    $document = $wps.Documents.Open($outputFullPath)

    # Validate all controls before changing any value.
    foreach ($tag in $fields) {
        $controls = $document.SelectContentControlsByTag($tag)

        if ($controls.Count -eq 0) {
            throw "Content control Tag was not found: $tag"
        }

        for ($index = 1; $index -le $controls.Count; $index++) {
            $control = $controls.Item($index)

            if ([int]$control.Type -ne 1) {
                throw "Tag $tag control $index is not plain text. Type=$($control.Type)."
            }

            if ([bool]$control.LockContents) {
                throw "Tag $tag control $index has locked contents."
            }
        }
    }

    $zeroWidthSpace = [string][char]0x200B
    $modifiedCount = 0

    foreach ($tag in $fields) {
        $controls = $document.SelectContentControlsByTag($tag)
        $value = [string]$values[$tag]

        if ($value.Length -eq 0) {
            $value = $zeroWidthSpace
        }

        for ($index = 1; $index -le $controls.Count; $index++) {
            $controls.Item($index).Range.Text = $value
            $modifiedCount++
        }
    }

    $document.Repaginate()
    $document.Save()
    $saved = $true

    Write-Host "Cover fill completed."
    Write-Host "Modified controls: $modifiedCount"
    Write-Host "Output: $outputFullPath"
}
finally {
    if ($null -ne $document) {
        try {
            if ($saved) {
                $document.Close(0)
            }
            else {
                $document.Close(0)
            }
        }
        catch {
            Write-Warning "Failed to close the WPS document: $($_.Exception.Message)"
        }

        [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($document)
    }

    if ($null -ne $wps) {
        try {
            $wps.Quit()
        }
        catch {
            Write-Warning "Failed to quit WPS: $($_.Exception.Message)"
        }

        [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($wps)
    }

    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
