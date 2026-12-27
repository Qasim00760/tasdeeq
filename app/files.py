from pathlib import Path
from uuid import UUID

import httpx

from .db import cfg, digest


def storage_headers():
    h = {"apikey": cfg.supabase_service_role_key}
    if not cfg.supabase_service_role_key.startswith("sb_secret_"):
        h["Authorization"] = "Bearer " + cfg.supabase_service_role_key
    return h


def delete_objects(org, ids):
    # Only exact UUID-based keys, never a workspace/bucket-wide prefix.
    keys = [f"{UUID(str(org))}/{UUID(str(i))}" for i in ids]
    if len(keys) > 1000:
        raise ValueError("Storage cleanup chunk exceeds 1000 objects")
    if not keys:
        return
    if cfg.local_files:
        for key in keys:
            (Path(".local/private") / key).unlink(missing_ok=True)
        return
    root = cfg.supabase_url.rstrip("/") + "/storage/v1/object/" + cfg.storage_bucket
    response = httpx.request(
        "DELETE", root, json={"prefixes": keys}, headers=storage_headers(), timeout=25
    )
    # Only advance the durable cleanup cursor after successful API removal.
    response.raise_for_status()


def storage(action, org, i, data=None, mime=None):
    if action == "delete":
        return delete_objects(org, [i])
    key = f"{UUID(str(org))}/{UUID(str(i))}"
    if cfg.local_files:
        path = Path(".local/private") / key
        if action == "get":
            return path.read_bytes()
        if action == "put":
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        return
    route = "authenticated/" if action == "get" else ""
    root = (
        cfg.supabase_url.rstrip("/")
        + "/storage/v1/object/"
        + route
        + cfg.storage_bucket
    )
    h = storage_headers()
    if action == "put":
        r = httpx.post(
            root + "/" + key,
            content=data,
            headers={**h, "Content-Type": mime},
            timeout=35,
        )
    else:
        r = httpx.get(root + "/" + key, headers=h, timeout=35)
    r.raise_for_status()
    return r.content


class SourceIntegrityError(Exception):
    """The persisted document is absent or no longer matches its upload hash."""


def verified_storage(org, i, expected_digest):
    try:
        data = storage("get", org, i)
    except FileNotFoundError as exc:
        raise SourceIntegrityError("Original invoice file is missing.") from exc
    except httpx.HTTPStatusError as exc:
        # Preserve transient/access errors as service errors rather than claiming loss.
        if exc.response.status_code == 404:
            raise SourceIntegrityError("Original invoice file is missing.") from exc
        raise
    if digest(data) != expected_digest:
        raise SourceIntegrityError(
            "Original invoice file does not match its recorded hash."
        )
    return data
