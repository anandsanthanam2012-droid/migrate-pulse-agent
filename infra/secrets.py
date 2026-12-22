"""Secret Manager integration with explicit local-dev env-var fallback."""

from __future__ import annotations

import os


def get_secret(
    secret_name: str,
    *,
    default: str | None = None,
    version: str = "latest",
) -> str | None:
    """Resolve a secret from GCP Secret Manager when GCP_PROJECT_ID is configured."""
    project_id = os.getenv("GCP_PROJECT_ID", "").strip()
    if project_id:
        try:
            from google.cloud import secretmanager  # type: ignore[import-not-found]

            client = secretmanager.SecretManagerServiceClient()
            name = f"projects/{project_id}/secrets/{secret_name}/versions/{version}"
            response = client.access_secret_version(request={"name": name})
            return response.payload.data.decode("utf-8")
        except ImportError:
            pass

    return os.getenv(secret_name, default)
