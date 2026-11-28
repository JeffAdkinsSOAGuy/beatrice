"""Connections to Azure: Claude on Foundry, Blob storage.

No keys anywhere. On Azure the app's managed identity is used; locally, your `az login`.
DefaultAzureCredential picks whichever is available.

Settings (App Service app settings, or environment variables locally):
    FOUNDRY_RESOURCE     Foundry resource name, e.g. jma0426
    CLAUDE_DEPLOYMENT    Claude deployment name on that resource, e.g. claude-opus-5-5
    FOUNDRY_SCOPE        token scope (default https://ai.azure.com/.default)
    STUDIO_STORAGE       storage account name
"""

import os
from functools import lru_cache


@lru_cache
def credential():
    from azure.identity import DefaultAzureCredential
    return DefaultAzureCredential(exclude_interactive_browser_credential=True)


@lru_cache
def claude():
    """Anthropic client for Claude on Azure Foundry, signed in with Entra ID."""
    from anthropic import AnthropicFoundry
    from azure.identity import get_bearer_token_provider
    resource = os.environ.get("FOUNDRY_RESOURCE")
    if not resource:
        raise RuntimeError("FOUNDRY_RESOURCE is not set.")
    scope = os.environ.get("FOUNDRY_SCOPE", "https://ai.azure.com/.default")
    return AnthropicFoundry(resource=resource,
                            azure_ad_token_provider=get_bearer_token_provider(credential(), scope))


def claude_model() -> str:
    return os.environ.get("CLAUDE_DEPLOYMENT", "claude-opus-5-5-A")


@lru_cache
def blobs():
    from azure.storage.blob import BlobServiceClient
    account = os.environ.get("STUDIO_STORAGE")
    if not account:
        raise RuntimeError("STUDIO_STORAGE is not set.")
    return BlobServiceClient(f"https://{account}.blob.core.windows.net", credential=credential())
