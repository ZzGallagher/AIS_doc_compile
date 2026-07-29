[CmdletBinding()]
param(
    [string[]]$InputPath = @(),
    [string]$JsonPath = "",
    [string]$OutputPath = "",
    [string[]]$TargetTag = @(),
    [switch]$PromptForTargetTag,
    [switch]$Visible,
    [switch]$Overwrite
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$defaultJsonPath = Join-Path (Join-Path $projectRoot "config") "cover_data.json"
$defaultOutputFolder = Join-Path $projectRoot "output"

function Remove-SurroundingQuotes {
    param([string]$Value)

    if ($null -eq $Value) {
        return ""
    }

    $trimmed = $Value.Trim()
    if ($trimmed.Length -ge 2) {
        $first = $trimmed.Substring(0, 1)
        $last = $trimmed.Substring($trimmed.Length - 1, 1)
        if (($first -eq '"' -and $last -eq '"') -or
            ($first -eq "'" -and $last -eq "'")) {
            return $trimmed.Substring(1, $trimmed.Length - 2)
        }
    }

    return $trimmed
}

function Get-FullPath {
    param([Parameter(Mandatory = $true)][string]$Path)

    $cleanPath = Remove-SurroundingQuotes -Value $Path
    if ([string]::IsNullOrWhiteSpace($cleanPath)) {
        throw "A required path is empty."
    }

    return [System.IO.Path]::GetFullPath($cleanPath)
}

function Get-UniqueOutputPath {
    param(
        [Parameter(Mandatory = $true)][string]$RequestedPath,
        [System.Collections.Generic.HashSet[string]]$ReservedPaths
    )

    $isReserved = $null -ne $ReservedPaths -and $ReservedPaths.Contains($RequestedPath)
    if (-not (Test-Path -LiteralPath $RequestedPath) -and -not $isReserved) {
        return $RequestedPath
    }

    $folder = [System.IO.Path]::GetDirectoryName($RequestedPath)
    $stem = [System.IO.Path]::GetFileNameWithoutExtension($RequestedPath)
    $extension = [System.IO.Path]::GetExtension($RequestedPath)
    $timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
    $candidate = Join-Path $folder ($stem + "_" + $timestamp + $extension)
    $counter = 1

    while (
        (Test-Path -LiteralPath $candidate) -or
        ($null -ne $ReservedPaths -and $ReservedPaths.Contains($candidate))
    ) {
        $candidate = Join-Path $folder (
            $stem + "_" + $timestamp + "_" + $counter + $extension
        )
        $counter++
    }

    return $candidate
}

function Select-DocxFiles {
    $dialog = $null

    try {
        [void][System.Reflection.Assembly]::LoadWithPartialName("System.Windows.Forms")
        $dialog = New-Object System.Windows.Forms.OpenFileDialog
        $dialog.Title = "Select one or more DOCX files"
        $dialog.Filter = "Word documents (*.docx)|*.docx"
        $dialog.Multiselect = $true
        $dialog.CheckFileExists = $true

        if ($dialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {
            throw "No input files were selected."
        }

        return @($dialog.FileNames)
    }
    catch {
        throw "Unable to open the multi-select file dialog: $($_.Exception.Message)"
    }
    finally {
        if ($null -ne $dialog) {
            $dialog.Dispose()
        }
    }
}

function Resolve-InputFiles {
    param([string[]]$Paths)

    $rawPaths = New-Object System.Collections.Generic.List[string]
    foreach ($pathValue in @($Paths)) {
        if ($null -eq $pathValue) {
            continue
        }

        foreach ($segment in ([string]$pathValue -split ";")) {
            $cleanSegment = Remove-SurroundingQuotes -Value $segment
            if (-not [string]::IsNullOrWhiteSpace($cleanSegment)) {
                $rawPaths.Add($cleanSegment)
            }
        }
    }

    if ($rawPaths.Count -eq 0) {
        $enteredPaths = Read-Host (
            "Input DOCX path(s) or folder " +
            "(separate paths with ;, Enter for multi-select dialog)"
        )

        if ([string]::IsNullOrWhiteSpace($enteredPaths)) {
            foreach ($selectedPath in @(Select-DocxFiles)) {
                $rawPaths.Add([string]$selectedPath)
            }
        }
        else {
            foreach ($segment in ($enteredPaths -split ";")) {
                $cleanSegment = Remove-SurroundingQuotes -Value $segment
                if (-not [string]::IsNullOrWhiteSpace($cleanSegment)) {
                    $rawPaths.Add($cleanSegment)
                }
            }
        }
    }

    $resolvedFiles = New-Object System.Collections.Generic.List[string]
    $seen = New-Object "System.Collections.Generic.HashSet[string]" (
        [System.StringComparer]::OrdinalIgnoreCase
    )

    foreach ($rawPath in $rawPaths) {
        $fullPath = Get-FullPath -Path $rawPath

        if (Test-Path -LiteralPath $fullPath -PathType Container) {
            $directoryFiles = @(
                Get-ChildItem -LiteralPath $fullPath -File -Filter "*.docx" |
                    Where-Object { $_.Name -notlike "~`$*" } |
                    Sort-Object FullName
            )

            if ($directoryFiles.Count -eq 0) {
                throw "Input folder contains no root-level DOCX files: $fullPath"
            }

            foreach ($file in $directoryFiles) {
                $fileFullPath = [System.IO.Path]::GetFullPath($file.FullName)
                if ($seen.Add($fileFullPath)) {
                    $resolvedFiles.Add($fileFullPath)
                }
            }

            continue
        }

        if (-not (Test-Path -LiteralPath $fullPath -PathType Leaf)) {
            throw "Input path does not exist: $fullPath"
        }

        if ([System.IO.Path]::GetExtension($fullPath) -ine ".docx") {
            throw "Input file must use the .docx extension: $fullPath"
        }

        if ([System.IO.Path]::GetFileName($fullPath) -like "~`$*") {
            throw "WPS/Word temporary lock files are not valid inputs: $fullPath"
        }

        if ($seen.Add($fullPath)) {
            $resolvedFiles.Add($fullPath)
        }
    }

    if ($resolvedFiles.Count -eq 0) {
        throw "No DOCX input files were resolved."
    }

    return @($resolvedFiles.ToArray())
}

function Resolve-OutputPlan {
    param(
        [Parameter(Mandatory = $true)][string[]]$InputFiles,
        [string]$RequestedOutputPath,
        [switch]$AllowOverwrite
    )

    $inputCount = $InputFiles.Count
    $outputValue = Remove-SurroundingQuotes -Value $RequestedOutputPath

    if ([string]::IsNullOrWhiteSpace($outputValue)) {
        if ($inputCount -eq 1) {
            $defaultOutputPath = Join-Path $defaultOutputFolder (
                [System.IO.Path]::GetFileNameWithoutExtension($InputFiles[0]) +
                "_tag_filled.docx"
            )
            $enteredOutputPath = Read-Host (
                "Output DOCX path or folder (Enter for $defaultOutputPath)"
            )
            $outputValue = if ([string]::IsNullOrWhiteSpace($enteredOutputPath)) {
                $defaultOutputPath
            }
            else {
                $enteredOutputPath
            }
        }
        else {
            $enteredOutputPath = Read-Host (
                "Output folder for $inputCount files (Enter for $defaultOutputFolder)"
            )
            $outputValue = if ([string]::IsNullOrWhiteSpace($enteredOutputPath)) {
                $defaultOutputFolder
            }
            else {
                $enteredOutputPath
            }
        }
    }

    $outputFullPath = Get-FullPath -Path $outputValue
    $useOutputFolder = $inputCount -gt 1

    if ($inputCount -eq 1) {
        if (Test-Path -LiteralPath $outputFullPath -PathType Container) {
            $useOutputFolder = $true
        }
        elseif ([System.IO.Path]::GetExtension($outputFullPath) -ine ".docx") {
            if (Test-Path -LiteralPath $outputFullPath -PathType Leaf) {
                throw "Output path is an existing non-DOCX file: $outputFullPath"
            }
            $useOutputFolder = $true
        }
    }
    elseif (
        (Test-Path -LiteralPath $outputFullPath -PathType Leaf) -or
        (
            -not (Test-Path -LiteralPath $outputFullPath) -and
            [System.IO.Path]::GetExtension($outputFullPath) -ieq ".docx"
        )
    ) {
        throw "Multiple inputs require an output folder, not a DOCX file: $outputFullPath"
    }

    $outputFolder = if ($useOutputFolder) {
        $outputFullPath
    }
    else {
        [System.IO.Path]::GetDirectoryName($outputFullPath)
    }

    if (Test-Path -LiteralPath $outputFolder -PathType Leaf) {
        throw "Output folder path points to a file: $outputFolder"
    }

    $inputSet = New-Object "System.Collections.Generic.HashSet[string]" (
        [System.StringComparer]::OrdinalIgnoreCase
    )
    foreach ($inputFile in $InputFiles) {
        [void]$inputSet.Add($inputFile)
    }

    $reserved = New-Object "System.Collections.Generic.HashSet[string]" (
        [System.StringComparer]::OrdinalIgnoreCase
    )
    $jobs = New-Object System.Collections.Generic.List[object]

    foreach ($inputFile in $InputFiles) {
        $candidate = if ($useOutputFolder) {
            Join-Path $outputFolder (
                [System.IO.Path]::GetFileNameWithoutExtension($inputFile) +
                "_tag_filled.docx"
            )
        }
        else {
            $outputFullPath
        }

        $candidate = [System.IO.Path]::GetFullPath($candidate)

        if ($inputSet.Contains($candidate)) {
            throw "An output path would overwrite an input DOCX: $candidate"
        }

        if ($AllowOverwrite.IsPresent) {
            if (-not $reserved.Add($candidate)) {
                throw "Multiple inputs resolve to the same output path: $candidate"
            }
        }
        else {
            $candidate = Get-UniqueOutputPath `
                -RequestedPath $candidate `
                -ReservedPaths $reserved
            [void]$reserved.Add($candidate)
        }

        $jobs.Add([pscustomobject]@{
            InputPath = $inputFile
            OutputPath = $candidate
        })
    }

    return @($jobs.ToArray())
}

function New-TemporaryOutputPath {
    param([Parameter(Mandatory = $true)][string]$FinalOutputPath)

    $folder = [System.IO.Path]::GetDirectoryName($FinalOutputPath)
    $stem = [System.IO.Path]::GetFileNameWithoutExtension($FinalOutputPath)

    do {
        $candidate = Join-Path $folder (
            "." + $stem + ".tagfill_tmp_" +
            [System.Guid]::NewGuid().ToString("N") + ".docx"
        )
    }
    while (Test-Path -LiteralPath $candidate)

    return $candidate
}

function Resolve-RequestedTags {
    param(
        [string[]]$Tags,
        [switch]$Prompt
    )

    $rawTags = New-Object System.Collections.Generic.List[string]
    foreach ($tagValue in @($Tags)) {
        if ($null -eq $tagValue) {
            continue
        }

        foreach ($segment in ([string]$tagValue -split "[;,]")) {
            $cleanTag = Remove-SurroundingQuotes -Value $segment
            if (-not [string]::IsNullOrWhiteSpace($cleanTag)) {
                $rawTags.Add($cleanTag)
            }
        }
    }

    if ($rawTags.Count -eq 0 -and $Prompt.IsPresent) {
        $enteredTags = Read-Host (
            "Target Tag(s), separated with ; " +
            "(Enter to fill every Tag in the JSON)"
        )

        if (-not [string]::IsNullOrWhiteSpace($enteredTags)) {
            foreach ($segment in ($enteredTags -split "[;,]")) {
                $cleanTag = Remove-SurroundingQuotes -Value $segment
                if (-not [string]::IsNullOrWhiteSpace($cleanTag)) {
                    $rawTags.Add($cleanTag)
                }
            }
        }
    }

    $resolvedTags = New-Object System.Collections.Generic.List[string]
    $seen = New-Object "System.Collections.Generic.HashSet[string]" (
        [System.StringComparer]::Ordinal
    )

    foreach ($tag in $rawTags) {
        if ($seen.Add($tag)) {
            $resolvedTags.Add($tag)
        }
    }

    return @($resolvedTags.ToArray())
}

function Read-TagValues {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [string[]]$RequestedTags = @()
    )

    try {
        $jsonText = Get-Content -LiteralPath $Path -Raw -Encoding UTF8
        $data = $jsonText | ConvertFrom-Json
    }
    catch {
        throw "Invalid UTF-8 JSON file: $($_.Exception.Message)"
    }

    if ($null -eq $data -or
        $data -is [System.Array] -or
        $data -is [string] -or
        $data -is [ValueType]) {
        throw "The JSON root must be an object whose keys are content-control Tags."
    }

    $properties = @($data.PSObject.Properties | Where-Object {
        $_.MemberType -eq [System.Management.Automation.PSMemberTypes]::NoteProperty
    })

    if ($properties.Count -eq 0) {
        throw "The JSON object must contain at least one Tag/value pair."
    }

    $selectedProperties = New-Object System.Collections.Generic.List[object]
    if ($RequestedTags.Count -eq 0) {
        foreach ($property in $properties) {
            $selectedProperties.Add($property)
        }
    }
    else {
        $missingTags = New-Object System.Collections.Generic.List[string]

        foreach ($requestedTag in $RequestedTags) {
            $matchedProperty = $null
            foreach ($property in $properties) {
                if ([string]::Equals(
                    [string]$property.Name,
                    [string]$requestedTag,
                    [System.StringComparison]::Ordinal
                )) {
                    $matchedProperty = $property
                    break
                }
            }

            if ($null -eq $matchedProperty) {
                $missingTags.Add([string]$requestedTag)
            }
            else {
                $selectedProperties.Add($matchedProperty)
            }
        }

        if ($missingTags.Count -gt 0) {
            throw (
                "Requested Target Tag(s) are missing from the JSON: " +
                ($missingTags -join ", ")
            )
        }
    }

    $values = [ordered]@{}
    foreach ($property in $selectedProperties) {
        $tag = [string]$property.Name
        $value = $property.Value

        if ([string]::IsNullOrWhiteSpace($tag)) {
            throw "JSON property names used as Tags must not be empty."
        }

        if ($null -eq $value -or $value -isnot [string]) {
            throw "JSON value for Tag '$tag' must be a string (null is not allowed)."
        }

        if ($value -match "[`r`n`t]") {
            throw "JSON value for Tag '$tag' must be single-line text without CR, LF, or TAB."
        }

        $values[$tag] = [string]$value
    }

    return $values
}

function Release-ComObject {
    param($ComObject)

    if ($null -ne $ComObject -and [System.Runtime.InteropServices.Marshal]::IsComObject($ComObject)) {
        [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($ComObject)
    }
}

function Get-ControlInventory {
    param(
        [Parameter(Mandatory = $true)]$Document,
        [Parameter(Mandatory = $true)]$Values,
        [switch]$VerifyText
    )

    $inventory = [ordered]@{}
    $errors = New-Object System.Collections.Generic.List[string]
    $zeroWidthSpace = [string][char]0x200B

    foreach ($entry in $Values.GetEnumerator()) {
        $tag = [string]$entry.Key
        $expectedText = if ([string]$entry.Value -eq "") {
            $zeroWidthSpace
        }
        else {
            [string]$entry.Value
        }

        $controls = $null
        try {
            $controls = $Document.SelectContentControlsByTag($tag)
            $count = [int]$controls.Count
            $inventory[$tag] = $count

            if ($count -eq 0) {
                $errors.Add("Content-control Tag was not found: $tag")
                continue
            }

            for ($index = 1; $index -le $count; $index++) {
                $control = $null
                try {
                    $control = $controls.Item($index)

                    # wdContentControlText = 1
                    if ([int]$control.Type -ne 1) {
                        $errors.Add(
                            "Tag '$tag' control $index is not a plain-text control. Type=$($control.Type)."
                        )
                    }

                    if ([bool]$control.LockContents) {
                        $errors.Add("Tag '$tag' control $index has locked contents.")
                    }

                    if ($VerifyText.IsPresent -and [string]$control.Range.Text -ne $expectedText) {
                        $errors.Add("Tag '$tag' control $index does not contain the expected text after save.")
                    }
                }
                finally {
                    Release-ComObject -ComObject $control
                }
            }
        }
        finally {
            Release-ComObject -ComObject $controls
        }
    }

    if ($errors.Count -gt 0) {
        throw "Document validation failed:`n`n$($errors -join "`n")"
    }

    return $inventory
}

function Open-WpsDocument {
    param(
        [Parameter(Mandatory = $true)]$Wps,
        [Parameter(Mandatory = $true)][string]$Path,
        [switch]$ReadOnly
    )

    if ($ReadOnly.IsPresent) {
        # Documents.Open(FileName, ConfirmConversions, ReadOnly)
        return $Wps.Documents.Open($Path, $false, $true)
    }

    return $Wps.Documents.Open($Path)
}

function Close-WpsDocument {
    param($Document)

    if ($null -ne $Document) {
        try {
            # wdDoNotSaveChanges = 0
            [void]$Document.Close(0)
        }
        finally {
            Release-ComObject -ComObject $Document
        }
    }
}

function Stop-Wps {
    param($Wps)

    if ($null -ne $Wps) {
        try {
            [void]$Wps.Quit()
        }
        finally {
            Release-ComObject -ComObject $Wps
        }
    }

    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}

function Invoke-TagFillJob {
    param(
        [Parameter(Mandatory = $true)]$Wps,
        [Parameter(Mandatory = $true)]$Job,
        [Parameter(Mandatory = $true)]$Values,
        [Parameter(Mandatory = $true)]$SourceInventory,
        [switch]$AllowOverwrite
    )

    $outputFolder = [System.IO.Path]::GetDirectoryName($Job.OutputPath)
    if (-not (Test-Path -LiteralPath $outputFolder -PathType Container)) {
        [void](New-Item -ItemType Directory -Path $outputFolder)
    }

    $workingPath = New-TemporaryOutputPath -FinalOutputPath $Job.OutputPath
    $document = $null
    $workingCreated = $false

    try {
        Copy-Item -LiteralPath $Job.InputPath -Destination $workingPath
        $workingCreated = $true

        $document = Open-WpsDocument -Wps $Wps -Path $workingPath
        $outputInventory = Get-ControlInventory -Document $document -Values $Values

        foreach ($tag in $SourceInventory.Keys) {
            if ([int]$SourceInventory[$tag] -ne [int]$outputInventory[$tag]) {
                throw "Control count changed before fill for Tag '$tag'."
            }
        }

        $zeroWidthSpace = [string][char]0x200B
        $modifiedCount = 0

        foreach ($entry in $Values.GetEnumerator()) {
            $tag = [string]$entry.Key
            $text = if ([string]$entry.Value -eq "") {
                $zeroWidthSpace
            }
            else {
                [string]$entry.Value
            }

            $controls = $null
            try {
                $controls = $document.SelectContentControlsByTag($tag)
                for ($index = 1; $index -le [int]$controls.Count; $index++) {
                    $control = $null
                    try {
                        $control = $controls.Item($index)
                        $control.Range.Text = $text
                        $modifiedCount++
                    }
                    finally {
                        Release-ComObject -ComObject $control
                    }
                }
            }
            finally {
                Release-ComObject -ComObject $controls
            }
        }

        $document.Repaginate()
        $document.Save()
        Close-WpsDocument -Document $document
        $document = $null

        $document = Open-WpsDocument -Wps $Wps -Path $workingPath -ReadOnly
        $savedInventory = Get-ControlInventory `
            -Document $document `
            -Values $Values `
            -VerifyText

        foreach ($tag in $SourceInventory.Keys) {
            if ([int]$SourceInventory[$tag] -ne [int]$savedInventory[$tag]) {
                throw "Control count changed after save for Tag '$tag'."
            }
        }

        Close-WpsDocument -Document $document
        $document = $null

        if ((Test-Path -LiteralPath $Job.OutputPath) -and -not $AllowOverwrite.IsPresent) {
            throw "Output appeared during processing and will not be overwritten: $($Job.OutputPath)"
        }

        Move-Item `
            -LiteralPath $workingPath `
            -Destination $Job.OutputPath `
            -Force:$AllowOverwrite.IsPresent
        $workingCreated = $false

        return $modifiedCount
    }
    finally {
        if ($null -ne $document) {
            try {
                Close-WpsDocument -Document $document
            }
            catch {
                Write-Warning "Failed to close a WPS document cleanly."
            }
        }

        if ($workingCreated -and (Test-Path -LiteralPath $workingPath -PathType Leaf)) {
            try {
                Remove-Item -LiteralPath $workingPath
            }
            catch {
                Write-Warning "Failed to remove temporary output: $workingPath"
            }
        }
    }
}

$inputFiles = @(Resolve-InputFiles -Paths $InputPath)

if ([string]::IsNullOrWhiteSpace($JsonPath)) {
    $enteredJsonPath = Read-Host "JSON path (Enter for $defaultJsonPath)"
    $JsonPath = if ([string]::IsNullOrWhiteSpace($enteredJsonPath)) {
        $defaultJsonPath
    }
    else {
        $enteredJsonPath
    }
}

$jsonFullPath = Get-FullPath -Path $JsonPath
if (-not (Test-Path -LiteralPath $jsonFullPath -PathType Leaf)) {
    throw "JSON file does not exist: $jsonFullPath"
}

$requestedTags = @(
    Resolve-RequestedTags `
        -Tags $TargetTag `
        -Prompt:$PromptForTargetTag.IsPresent
)
$values = Read-TagValues -Path $jsonFullPath -RequestedTags $requestedTags
$jobs = @(
    Resolve-OutputPlan `
        -InputFiles $inputFiles `
        -RequestedOutputPath $OutputPath `
        -AllowOverwrite:$Overwrite.IsPresent
)

$wps = $null
$document = $null
$sourceInventories = @{}
$results = New-Object System.Collections.Generic.List[object]

try {
    $wps = New-Object -ComObject "kwps.Application"
    $wps.Visible = $Visible.IsPresent
    $wps.DisplayAlerts = 0

    # Validate every selected document before creating the first output.
    foreach ($job in $jobs) {
        try {
            $document = Open-WpsDocument -Wps $wps -Path $job.InputPath -ReadOnly
            $sourceInventories[$job.InputPath] = Get-ControlInventory `
                -Document $document `
                -Values $values
            Close-WpsDocument -Document $document
            $document = $null
        }
        catch {
            throw (
                "Input DOCX validation failed: $($job.InputPath)`n" +
                $_.Exception.Message
            )
        }
    }

    foreach ($job in $jobs) {
        try {
            $modifiedCount = Invoke-TagFillJob `
                -Wps $wps `
                -Job $job `
                -Values $values `
                -SourceInventory $sourceInventories[$job.InputPath] `
                -AllowOverwrite:$Overwrite.IsPresent
        }
        catch {
            throw (
                "Tag fill failed for input DOCX: $($job.InputPath)`n" +
                $_.Exception.Message
            )
        }

        $results.Add([pscustomobject]@{
            InputPath = $job.InputPath
            OutputPath = $job.OutputPath
            ModifiedControls = $modifiedCount
        })
    }
}
catch {
    if ($results.Count -gt 0) {
        Write-Warning (
            "$($results.Count) output file(s) completed before the batch failed."
        )
    }
    throw
}
finally {
    if ($null -ne $document) {
        try {
            Close-WpsDocument -Document $document
        }
        catch {
            Write-Warning "Failed to close the WPS validation document cleanly."
        }
    }

    Stop-Wps -Wps $wps
}

$totalModified = 0
foreach ($result in $results) {
    $totalModified += [int]$result.ModifiedControls
}

Write-Host ""
Write-Host "Tag text fill completed."
Write-Host "Files processed: $($results.Count)"
Write-Host "Selected Tags: $($values.Count)"
Write-Host "Target Tag names: $($values.Keys -join ', ')"
Write-Host "Modified controls: $totalModified"
Write-Host "Outputs:"
foreach ($result in $results) {
    Write-Host "  $($result.OutputPath)"
}
