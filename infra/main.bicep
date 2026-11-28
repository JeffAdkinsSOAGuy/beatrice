// Beatrice Studio: App Service (Linux, Python) behind Google sign-in, with private storage,
// a Key Vault for the Google client secret, and a managed identity for everything.
// Deploy with infra/deploy.ps1. Role assignments on the Foundry resource (jma0426, another
// resource group) are made by the deploy script.

@description('Azure region for storage and Key Vault.')
param location string = resourceGroup().location

@description('Azure region for the App Service plan and web app (can differ when a region is out of capacity).')
param appLocation string = location

@description('Short name used for all resources. The web app is <name>.azurewebsites.net.')
param name string = 'beatrice-studio'

@description('Google OAuth client ID. Leave empty until the Google client exists; until then every request gets 401.')
param googleClientId string = ''

@description('Foundry (AI Services) resource with the Claude and image deployments.')
param foundryResource string = 'jma0426'

param claudeDeployment string = 'claude-opus-5-5-A'

@description('The story repo the Studio reads and commits to.')
param repoUrl string = 'https://github.com/JeffAdkinsSOAGuy/beatrice.git'
param imageDeployment string = 'gpt-image-2'

@description('App Service plan SKU. B1 is the smallest that supports always-on.')
param planSku string = 'B1'

var suffix = uniqueString(resourceGroup().id)
var storageName = toLower('bstudio${take(suffix, 10)}')
var vaultName = 'kv-bstudio-${take(suffix, 8)}'
var googleEnabled = !empty(googleClientId)

resource plan 'Microsoft.Web/serverfarms@2023-12-01' = {
  name: '${name}-plan'
  location: appLocation
  kind: 'linux'
  sku: { name: planSku }
  properties: { reserved: true }
}

resource storage 'Microsoft.Storage/storageAccounts@2023-01-01' = {
  name: storageName
  location: location
  kind: 'StorageV2'
  sku: { name: 'Standard_LRS' }
  properties: {
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-01-01' = {
  parent: storage
  name: 'default'
  properties: {
    deleteRetentionPolicy: { enabled: true, days: 14 }
    containerDeleteRetentionPolicy: { enabled: true, days: 14 }
  }
}

// proposed: generated candidates (faces, views, concept images, audio WIP)
// private: people's details, correspondence (actors, lawyers)
resource containers 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-01-01' = [for c in ['proposed', 'private']: {
  parent: blobService
  name: c
  properties: { publicAccess: 'None' }
}]

resource vault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: vaultName
  location: location
  properties: {
    tenantId: subscription().tenantId
    sku: { family: 'A', name: 'standard' }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 30
  }
}

resource site 'Microsoft.Web/sites@2023-12-01' = {
  name: name
  location: appLocation
  kind: 'app,linux'
  identity: { type: 'SystemAssigned' }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    siteConfig: {
      linuxFxVersion: 'PYTHON|3.12'
      appCommandLine: 'python -m gunicorn -k uvicorn.workers.UvicornWorker -w 2 -b 0.0.0.0:8000 --timeout 600 app.main:app'
      alwaysOn: true
      ftpsState: 'Disabled'
      minTlsVersion: '1.2'
      http20Enabled: true
      healthCheckPath: '/api/health'
      appSettings: [
        // Packages are built for Linux by deploy.ps1 and shipped in the zip; no build on the server.
        { name: 'SCM_DO_BUILD_DURING_DEPLOYMENT', value: 'false' }
        // Mount the deployed zip as wwwroot (read-only) instead of unpacking thousands of files.
        { name: 'WEBSITE_RUN_FROM_PACKAGE', value: '1' }
        { name: 'PYTHONPATH', value: '/home/site/wwwroot/.python_packages/lib/site-packages' }
        { name: 'WEBSITES_PORT', value: '8000' }
        { name: 'FOUNDRY_RESOURCE', value: foundryResource }
        { name: 'CLAUDE_DEPLOYMENT', value: claudeDeployment }
        { name: 'AZURE_OPENAI_ENDPOINT', value: 'https://${foundryResource}.services.ai.azure.com' }
        { name: 'AZURE_IMAGE_DEPLOYMENT', value: imageDeployment }
        { name: 'STUDIO_STORAGE', value: storage.name }
        { name: 'GOOGLE_PROVIDER_AUTHENTICATION_SECRET', value: '@Microsoft.KeyVault(VaultName=${vault.name};SecretName=google-client-secret)' }
        // The story repo: cloned into persistent /home on start, pulled before reads, pushed on commit.
        { name: 'GITHUB_TOKEN', value: '@Microsoft.KeyVault(VaultName=${vault.name};SecretName=github-token)' }
        { name: 'STUDIO_REPO_URL', value: repoUrl }
        { name: 'STUDIO_REPO_DIR', value: '/home/repo/beatrice' }
        { name: 'STUDIO_STATE_DIR', value: '/home/studio-state' }
        // STUDIO_ROLES (email -> role) is set by deploy.ps1, never in this file.
      ]
    }
  }
}

// App Service authentication: Google only, everything requires sign-in except the health probe.
resource auth 'Microsoft.Web/sites/config@2023-12-01' = {
  parent: site
  name: 'authsettingsV2'
  properties: {
    platform: { enabled: true }
    globalValidation: {
      requireAuthentication: true
      unauthenticatedClientAction: googleEnabled ? 'RedirectToLoginPage' : 'Return401'
      redirectToProvider: googleEnabled ? 'google' : null
      excludedPaths: [ '/api/health' ]
    }
    identityProviders: {
      google: {
        enabled: googleEnabled
        registration: {
          clientId: googleClientId
          clientSecretSettingName: 'GOOGLE_PROVIDER_AUTHENTICATION_SECRET'
        }
        login: { scopes: [ 'openid', 'profile', 'email' ] }
      }
    }
    login: {
      tokenStore: { enabled: true }
    }
    httpSettings: { requireHttps: true }
  }
}

// The app's identity: read/write blobs, read the Google secret.
var blobDataContributor = 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
var keyVaultSecretsUser = '4633458b-17de-408a-b874-0445c86b69e6'

resource siteBlobRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: storage
  name: guid(storage.id, site.id, blobDataContributor)
  properties: {
    principalId: site.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', blobDataContributor)
  }
}

resource siteVaultRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: vault
  name: guid(vault.id, site.id, keyVaultSecretsUser)
  properties: {
    principalId: site.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsUser)
  }
}

output siteName string = site.name
output siteUrl string = 'https://${site.properties.defaultHostName}'
output principalId string = site.identity.principalId
output storageName string = storage.name
output vaultName string = vault.name
output googleRedirectUri string = 'https://${site.properties.defaultHostName}/.auth/login/google/callback'
