# Compatibility entry point. Install the tooling from the repository root first.
Param (
    [Parameter(Mandatory = $true)][string]$release,
    [Parameter(Mandatory = $true)][string]$outputfile
)
xaod-types extract $release $outputfile
exit $LASTEXITCODE
