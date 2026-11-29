<#
Deploy Beatrice Studio to Azure. Safe to re-run: every step creates or updates.

    .\infra\deploy.ps1 -OwnerEmail you@gmail.com
    .\infra\deploy.ps1 -OwnerEmail you@gmail.com -GoogleClientId 1234-abc.apps.googleusercontent.com
    .\infra\deploy.ps1 -AppOnly          # just push new app code

Needs: az CLI signed in (az login --tenant <tenant>) with rights on the subscription.
Never put secrets in this file. The Google client secret goes into Key Vault with:
    az keyvault secret set --vault-name <vault> --name google-client-secret --value <secret>
#>
param(
  [string]$Subscription = 'Azure subscription 1',
  [string]$ResourceGroup = 'rg-beatrice-studio',
  [string]$Location = 'swedencentral',
  [string]$AppLocation = 'westeurope',
  [string]$Name = 'beatrice-studio',
  [string]$OwnerEmail = '',
  [string]$GoogleClientId = '',
  [string]$FoundryResource = 'jma0426',
  [string]$FoundryGroup = 'rg-foundry',
  [string]$ClaudeDeployment = 'claude-opus-5-5-A',   # created in the Foundry portal (accepts Anthropic's terms)
  [string]$ClaudeModelVersion = '2',
  [int]$ClaudeCapacity = 40,   # thousand tokens/min; the subscription's quota for Opus 5.5 is 40
  # Required by Azure for Anthropic models; passed to the model provider. Ask Jeff; never guess.
  [string]$ClaudeOrgName = 'People Without Money Productions',
  [string]$ClaudeIndustry = 'Media & Entertainment',
  [string]$ClaudeCountry = 'US',
  [string]$CogApiVersion = '2025-10-01-preview',   # older versions ignore modelProviderData
  [switch]$AppOnly
)
# az writes warnings to stderr; Windows PowerShell treats that as an error under 'Stop'.
# Failures are detected from az's exit code instead.
$ErrorActionPreference = 'Continue'
$env:AZURE_CORE_ONLY_SHOW_ERRORS = 'true'
$Root = Split-Path -Parent $PSScriptRoot

function Invoke-Az([string[]]$a) {
  $res = & az @a 2>&1
  $err = @($res | Where-Object { $_ -is [System.Management.Automation.ErrorRecord] } | ForEach-Object { "$_" })
  $out = @($res | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] })
  if ($LASTEXITCODE -ne 0) { throw "az $($a[0..2] -join ' ') failed:`n$($err -join "`n")" }
  return ($out -join "`n")
}

Invoke-Az @('account', 'set', '--subscription', $Subscription) | Out-Null

if (-not $AppOnly) {
  Write-Host "== Resource group $ResourceGroup ($Location)"
  Invoke-Az @('group', 'create', '-n', $ResourceGroup, '-l', $Location, '-o', 'none') | Out-Null

  # Bicep replaces all app settings; keep the access list (STUDIO_ROLES) across runs.
  $savedRoles = ''
  $siteExists = & az webapp show -n $Name -g $ResourceGroup --query name -o tsv 2>$null
  if ($siteExists) {
    $savedRoles = Invoke-Az @('webapp', 'config', 'appsettings', 'list', '-n', $Name, '-g', $ResourceGroup,
      '--query', "[?name=='STUDIO_ROLES'].value | [0]", '-o', 'tsv')
  }

  Write-Host "== Infrastructure (Bicep)"
  $outs = Invoke-Az @('deployment', 'group', 'create', '-g', $ResourceGroup, '-n', 'studio',
    '--template-file', "$Root\infra\main.bicep",
    '--parameters', "name=$Name", "location=$Location", "appLocation=$AppLocation", "googleClientId=$GoogleClientId",
    "foundryResource=$FoundryResource", "claudeDeployment=$ClaudeDeployment",
    '--query', 'properties.outputs', '-o', 'json') | ConvertFrom-Json
  $principal = $outs.principalId.value
  $storage = $outs.storageName.value
  $vault = $outs.vaultName.value
  Write-Host "   site: $($outs.siteUrl.value)"

  Write-Host "== Claude deployment $ClaudeDeployment on $FoundryResource"
  $have = Invoke-Az @('cognitiveservices', 'account', 'deployment', 'list', '-n', $FoundryResource, '-g', $FoundryGroup,
    '--query', "[?name=='$ClaudeDeployment'].name", '-o', 'tsv')
  if (-not $have) {
    if (-not ($ClaudeOrgName -and $ClaudeIndustry -and $ClaudeCountry)) {
      Write-Warning 'Skipped: Anthropic models need -ClaudeOrgName, -ClaudeIndustry and -ClaudeCountry (e.g. US).'
    } else {
      $foundryIdForDeploy = Invoke-Az @('cognitiveservices', 'account', 'show', '-n', $FoundryResource, '-g', $FoundryGroup, '--query', 'id', '-o', 'tsv')
      $body = @{
        sku = @{ name = 'GlobalStandard'; capacity = $ClaudeCapacity }
        properties = @{
          model = @{ format = 'Anthropic'; name = 'claude-opus-5-5'; version = $ClaudeModelVersion }
          modelProviderData = @{ organizationName = $ClaudeOrgName; industry = $ClaudeIndustry; countryCode = $ClaudeCountry }
        }
      } | ConvertTo-Json -Depth 5 -Compress
      $tmpBody = New-TemporaryFile
      Set-Content -Encoding ascii $tmpBody $body
      Invoke-Az @('rest', '--method', 'put',
        '--url', "https://management.azure.com$foundryIdForDeploy/deployments/$($ClaudeDeployment)?api-version=$CogApiVersion",
        '--body', "@$tmpBody", '-o', 'none') | Out-Null
      Remove-Item $tmpBody
      Write-Host '   created'
    }
  } else { Write-Host '   already there' }

  Write-Host "== Roles for the app on $FoundryResource (Claude, images)"
  $foundryId = Invoke-Az @('cognitiveservices', 'account', 'show', '-n', $FoundryResource, '-g', $FoundryGroup, '--query', 'id', '-o', 'tsv')
  foreach ($role in 'Cognitive Services User', 'Cognitive Services OpenAI User', 'Azure AI User') {
    & az role assignment create --assignee-object-id $principal --assignee-principal-type ServicePrincipal `
      --role $role --scope $foundryId -o none 2>$null
    Write-Host "   $role"
  }

  Write-Host "== Your own access (local development, setting the Google secret)"
  $me = Invoke-Az @('ad', 'signed-in-user', 'show', '--query', 'id', '-o', 'tsv')
  $storageId = Invoke-Az @('storage', 'account', 'show', '-n', $storage, '-g', $ResourceGroup, '--query', 'id', '-o', 'tsv')
  $vaultId = Invoke-Az @('keyvault', 'show', '-n', $vault, '-g', $ResourceGroup, '--query', 'id', '-o', 'tsv')
  & az role assignment create --assignee-object-id $me --assignee-principal-type User --role 'Storage Blob Data Contributor' --scope $storageId -o none 2>$null
  & az role assignment create --assignee-object-id $me --assignee-principal-type User --role 'Key Vault Secrets Officer' --scope $vaultId -o none 2>$null
  Write-Host "   blob data + Key Vault secrets"

  if ($OwnerEmail -or $savedRoles) {
    Write-Host "== Access list (STUDIO_ROLES)"
    $current = $savedRoles
    $roles = @{}
    if ($current) { ($current | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $roles[$_.Name] = $_.Value } }
    if ($OwnerEmail) { $roles[$OwnerEmail.ToLower()] = 'owner' }
    $json = ($roles | ConvertTo-Json -Compress)
    $tmp = New-TemporaryFile
    '[' + (@{ name = 'STUDIO_ROLES'; value = $json; slotSetting = $false } | ConvertTo-Json -Compress) + ']' | Set-Content -Encoding ascii $tmp
    Invoke-Az @('webapp', 'config', 'appsettings', 'set', '-n', $Name, '-g', $ResourceGroup, '--settings', "@$tmp", '-o', 'none') | Out-Null
    Remove-Item $tmp
    Write-Host "   $($roles.Count) account(s) on the list"
  }

  Write-Host ""
  Write-Host "Google sign-in redirect URI: $($outs.googleRedirectUri.value)"
  Write-Host "Key Vault for the Google secret: $vault"
}

Write-Host "== App code"
# Build the zip with Python: Windows PowerShell's Compress-Archive writes backslash paths,
# which Linux App Service unpacks as flat files named 'app\main.py'.
$zip = Join-Path $env:TEMP 'beatrice-studio.zip'
if (Test-Path $zip) { Remove-Item $zip }
$py = @"
import subprocess, sys, zipfile, pathlib, tempfile, shutil, atexit
root = pathlib.Path(sys.argv[1]); out = sys.argv[2]
tmp = tempfile.mkdtemp(prefix='beatrice-studio-pkgs-')
atexit.register(shutil.rmtree, tmp, True)  # always remove the downloaded packages (a few hundred MB)
pkgs = pathlib.Path(tmp) / 'site-packages'
# Linux (manylinux) wheels for App Service's Python 3.12, installed here, shipped in the zip.
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '-r', str(root / 'requirements.txt'),
                '--target', str(pkgs), '--platform', 'manylinux2014_x86_64', '--platform', 'manylinux_2_17_x86_64',
                '--implementation', 'cp', '--python-version', '3.12', '--only-binary=:all:', '--upgrade'], check=True)
# Pre-flight: every third-party module the app imports must be in the bundle, or the app
# won't start on Azure (and the site goes down until the next deploy).
import ast
need = set()
for f in (root / 'app').rglob('*.py'):
    for node in ast.walk(ast.parse(f.read_text(encoding='utf-8'))):
        if isinstance(node, ast.Import):
            need |= {a.name.split('.')[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            need.add(node.module.split('.')[0])
missing = sorted(m for m in need - set(sys.stdlib_module_names) - {'app', 'fountain_compare'}
                 if not ((pkgs / m).is_dir() or (pkgs / (m + '.py')).exists()))
if missing:
    sys.exit('Not in the bundle (add to studio/requirements.txt): ' + ', '.join(missing))
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
    z.write(root / 'requirements.txt', 'requirements.txt')
    for f in (root / 'app').rglob('*'):
        if f.is_file() and '__pycache__' not in f.parts:
            z.write(f, f.relative_to(root).as_posix())
    for f in pkgs.rglob('*'):
        if f.is_file() and '__pycache__' not in f.parts:
            z.write(f, '.python_packages/lib/site-packages/' + f.relative_to(pkgs).as_posix())
    n = len(z.namelist())
print(n, 'files')
"@
& python -c $py "$Root\studio" $zip
if ($LASTEXITCODE -ne 0) { throw 'Could not build the app zip.' }
# Don't let az wait for start-up: its 10-minute limit can expire on a slow first start even
# though the site comes up. Upload, then watch the app's own health endpoint for the new version.
try {
  Invoke-Az @('webapp', 'deploy', '-n', $Name, '-g', $ResourceGroup, '--src-path', $zip, '--type', 'zip',
    '--track-status', 'false', '-o', 'none') | Out-Null
} finally {
  Remove-Item $zip -ErrorAction SilentlyContinue   # don't leave the bundle in Temp
}
$want = (Select-String -Path "$Root\studio\app\main.py" -Pattern '^VERSION = "([^"]+)"').Matches[0].Groups[1].Value
$url = "https://$Name.azurewebsites.net/api/health"
Write-Host "Uploaded. Waiting for version $want at $url"
for ($i = 0; $i -lt 90; $i++) {
  try { $h = Invoke-RestMethod -Uri $url -TimeoutSec 15 } catch { $h = $null }
  if ($h -and $h.version -eq $want) { Write-Host "Live: $want"; break }
  Start-Sleep -Seconds 10
}
if (-not ($h -and $h.version -eq $want)) { throw "Version $want didn't come up within 15 minutes; check the app's logs." }
Write-Host "Done."
