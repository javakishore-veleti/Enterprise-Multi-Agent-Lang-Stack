"""Patient batch staging (v2).

Batches are folders named YYYY-MM-DD-HH-MM-SS that hold *.jsonl files. They
sit in a staging location (local folder, s3://bucket/prefix or
azure://container/prefix) until the populate job loads them into Neo4j, after
which they are moved to the archive location.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import threading
import uuid
from abc import ABC, abstractmethod
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from core.config import get_settings
from services.patient_loader import load_batch_folder

BATCH_NAME_FORMAT = "%Y-%m-%d-%H-%M-%S"
BATCH_NAME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2}$")
ARCHIVE_SUFFIX = "Archived/Raw/PatientsData/Neo4j-Ingest"
ERROR_MESSAGE_CHARS = 1000
STATUS_FILTERS = ("pending", "ingested", "all")


class StorageUnavailableError(RuntimeError):
    """A cloud storage SDK is not installed or not configured."""


# ---------------------------------------------------------------------------
# Batch names
# ---------------------------------------------------------------------------

def parse_batch_name(name: str) -> datetime:
    """Return the datetime encoded in a batch folder name, or raise ValueError."""
    if not isinstance(name, str) or not BATCH_NAME_RE.match(name):
        raise ValueError(f"Invalid batch folder name: {name!r}")
    return datetime.strptime(name, BATCH_NAME_FORMAT)


def is_valid_batch_name(name: str) -> bool:
    try:
        parse_batch_name(name)
    except ValueError:
        return False
    return True


# ---------------------------------------------------------------------------
# Locations and settings
# ---------------------------------------------------------------------------

def _split_remote(rest: str, scheme: str) -> tuple[str, str]:
    rest = rest.strip().strip("/")
    bucket, _, prefix = rest.partition("/")
    prefix = prefix.strip("/")
    if not bucket:
        raise ValueError(f"{scheme} location must look like {scheme}://name/prefix")
    if any(part == ".." for part in prefix.split("/")):
        raise ValueError("location prefix must not contain '..'")
    return bucket, prefix


def normalize_location(raw: Any) -> str:
    """Validate a staging location and return its normalized form."""
    if raw is None or not str(raw).strip():
        raise ValueError("location must not be empty")
    value = str(raw).strip()
    lowered = value.lower()
    if lowered.startswith("s3://"):
        bucket, prefix = _split_remote(value[len("s3://"):], "s3")
        return f"s3://{bucket}" + (f"/{prefix}" if prefix else "")
    if lowered.startswith("azure://"):
        container, prefix = _split_remote(value[len("azure://"):], "azure")
        return f"azure://{container}" + (f"/{prefix}" if prefix else "")
    if "://" in value:
        raise ValueError(
            "unsupported location; use an absolute local path, s3://bucket/prefix "
            "or azure://container/prefix"
        )
    expanded = os.path.expanduser(value)
    if not os.path.isabs(expanded):
        raise ValueError("local location must be an absolute path (or start with ~)")
    return os.path.normpath(expanded)


def storage_type_for(location: str) -> str:
    lowered = location.lower()
    if lowered.startswith("s3://"):
        return "s3"
    if lowered.startswith("azure://"):
        return "azure_blob"
    return "local"


def _settings_path() -> Path:
    settings = get_settings()
    path = Path(settings["patients_settings_path"])
    if not path.is_absolute():
        path = Path(settings["project_root"]) / path
    return path


def default_location() -> str:
    return normalize_location(get_settings()["patients_default_staging_dir"])


def load_location() -> str:
    """Return the saved staging location, or the default when none is saved."""
    path = _settings_path()
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            saved = data.get("location") if isinstance(data, dict) else None
            if saved:
                return normalize_location(saved)
        except (OSError, ValueError):
            pass  # corrupt or invalid settings fall back to the default
    return default_location()


def save_location(raw: Any) -> dict:
    """Validate and persist a staging location override."""
    location = normalize_location(raw)
    record = {
        "location": location,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    path = _settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(record, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return record


def archive_location_for(location: str) -> str:
    """Archive destination for batches staged at ``location``."""
    kind = storage_type_for(location)
    if kind == "local":
        return normalize_location(get_settings()["patients_archive_dir"])
    bucket_or_container, prefix = _split_remote(location.split("://", 1)[1], kind)
    scheme = "s3" if kind == "s3" else "azure"
    return f"{scheme}://{bucket_or_container}/{ARCHIVE_SUFFIX}"


def store_for(location: str) -> "BatchStore":
    kind = storage_type_for(location)
    if kind == "s3":
        bucket, prefix = _split_remote(location[len("s3://"):], "s3")
        return S3BatchStore(bucket, prefix)
    if kind == "azure_blob":
        container, prefix = _split_remote(location[len("azure://"):], "azure")
        return AzureBlobStore(container, prefix)
    return LocalBatchStore(location)


# ---------------------------------------------------------------------------
# Storage adapters
# ---------------------------------------------------------------------------

class BatchStore(ABC):
    """A location holding batch folders. list_batches returns dicts with
    name, file_count and total_bytes for each valid batch folder."""

    root: str

    @abstractmethod
    def list_batches(self) -> list[dict]:
        ...

    @abstractmethod
    def loader_path(self, name: str) -> str:
        ...

    @abstractmethod
    def move_batch(self, name: str, dest_location: str) -> str:
        """Move batch ``name`` under ``dest_location`` and return its new path."""


class LocalBatchStore(BatchStore):
    def __init__(self, root: str):
        self.root = root

    def list_batches(self) -> list[dict]:
        base = Path(self.root)
        if not base.is_dir():
            return []
        items = []
        for child in sorted(base.iterdir()):
            if not child.is_dir() or not is_valid_batch_name(child.name):
                continue
            files = [f for f in child.glob("*.jsonl") if f.is_file()]
            items.append({
                "name": child.name,
                "file_count": len(files),
                "total_bytes": sum(f.stat().st_size for f in files),
            })
        return items

    def loader_path(self, name: str) -> str:
        return str(Path(self.root) / name)

    def move_batch(self, name: str, dest_location: str) -> str:
        if storage_type_for(dest_location) != "local":
            raise ValueError("local batches can only be archived to a local location")
        dest_dir = Path(dest_location)
        dest_dir.mkdir(parents=True, exist_ok=True)
        target = dest_dir / name
        if target.exists():
            raise FileExistsError(f"Archive already contains {name}")
        shutil.move(str(Path(self.root) / name), str(target))
        return str(target)


class S3BatchStore(BatchStore):
    def __init__(self, bucket: str, prefix: str = ""):
        self.bucket = bucket
        self.prefix = prefix.strip("/")
        self.root = f"s3://{bucket}" + (f"/{self.prefix}" if self.prefix else "")

    def _client(self):
        try:
            import boto3  # lazy: optional dependency
        except ImportError as exc:
            raise StorageUnavailableError(
                "S3 storage needs boto3; install it to use s3:// locations"
            ) from exc
        return boto3.client("s3")

    def _key_prefix(self, name: str | None = None) -> str:
        parts = [p for p in (self.prefix, name) if p]
        return "/".join(parts) + ("/" if parts else "")

    def list_batches(self) -> list[dict]:
        client = self._client()
        paginator = client.get_paginator("list_objects_v2")
        items = []
        for page in paginator.paginate(Bucket=self.bucket, Prefix=self._key_prefix(), Delimiter="/"):
            for common in page.get("CommonPrefixes", []):
                name = common["Prefix"][len(self._key_prefix()):].strip("/")
                if not is_valid_batch_name(name):
                    continue
                file_count = 0
                total_bytes = 0
                obj_pages = paginator.paginate(Bucket=self.bucket, Prefix=self._key_prefix(name))
                for obj_page in obj_pages:
                    for obj in obj_page.get("Contents", []):
                        if obj["Key"].endswith(".jsonl"):
                            file_count += 1
                            total_bytes += obj["Size"]
                items.append({"name": name, "file_count": file_count, "total_bytes": total_bytes})
        return items

    def loader_path(self, name: str) -> str:
        return f"s3://{self.bucket}/{self._key_prefix(name).rstrip('/')}"

    def move_batch(self, name: str, dest_location: str) -> str:
        if storage_type_for(dest_location) != "s3":
            raise ValueError("s3 batches can only be archived to an s3 location")
        dest = S3BatchStore(*_split_remote(dest_location[len("s3://"):], "s3"))
        client = self._client()
        src_prefix = self._key_prefix(name)
        dest_prefix = dest._key_prefix(name)
        keys = []
        paginator = client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=src_prefix):
            keys.extend(obj["Key"] for obj in page.get("Contents", []))
        for key in keys:
            new_key = dest_prefix + key[len(src_prefix):]
            client.copy_object(
                Bucket=dest.bucket,
                Key=new_key,
                CopySource={"Bucket": self.bucket, "Key": key},
            )
        for start in range(0, len(keys), 1000):
            chunk = keys[start:start + 1000]
            client.delete_objects(
                Bucket=self.bucket,
                Delete={"Objects": [{"Key": k} for k in chunk], "Quiet": True},
            )
        return f"s3://{dest.bucket}/{dest_prefix.rstrip('/')}"


class AzureBlobStore(BatchStore):
    def __init__(self, container: str, prefix: str = ""):
        self.container = container
        self.prefix = prefix.strip("/")
        self.root = f"azure://{container}" + (f"/{self.prefix}" if self.prefix else "")

    def _container_client(self, container: str | None = None):
        try:
            from azure.storage.blob import BlobServiceClient  # lazy: optional dependency
        except ImportError as exc:
            raise StorageUnavailableError(
                "Azure storage needs azure-storage-blob; install it to use azure:// locations"
            ) from exc
        conn = os.getenv("AZURE_STORAGE_CONNECTION_STRING", "")
        if conn:
            service = BlobServiceClient.from_connection_string(conn)
        else:
            account_url = os.getenv("AZURE_STORAGE_ACCOUNT_URL", "")
            if not account_url:
                raise StorageUnavailableError(
                    "Azure storage is not configured; set AZURE_STORAGE_CONNECTION_STRING "
                    "or AZURE_STORAGE_ACCOUNT_URL"
                )
            from azure.identity import DefaultAzureCredential  # lazy

            service = BlobServiceClient(account_url, credential=DefaultAzureCredential())
        return service.get_container_client(container or self.container)

    def _key_prefix(self, name: str | None = None) -> str:
        parts = [p for p in (self.prefix, name) if p]
        return "/".join(parts) + ("/" if parts else "")

    def list_batches(self) -> list[dict]:
        container = self._container_client()
        items = []
        for entry in container.walk_blobs(name_starts_with=self._key_prefix(), delimiter="/"):
            if not entry.name.endswith("/"):
                continue
            name = entry.name[len(self._key_prefix()):].strip("/")
            if not is_valid_batch_name(name):
                continue
            file_count = 0
            total_bytes = 0
            for blob in container.list_blobs(name_starts_with=self._key_prefix(name)):
                if blob.name.endswith(".jsonl"):
                    file_count += 1
                    total_bytes += blob.size or 0
            items.append({"name": name, "file_count": file_count, "total_bytes": total_bytes})
        return items

    def loader_path(self, name: str) -> str:
        return f"azure://{self.container}/{self._key_prefix(name).rstrip('/')}"

    def move_batch(self, name: str, dest_location: str) -> str:
        if storage_type_for(dest_location) != "azure_blob":
            raise ValueError("azure batches can only be archived to an azure location")
        dest = AzureBlobStore(*_split_remote(dest_location[len("azure://"):], "azure"))
        src_container = self._container_client()
        dest_container = self._container_client(dest.container)
        src_prefix = self._key_prefix(name)
        dest_prefix = dest._key_prefix(name)
        blob_names = [b.name for b in src_container.list_blobs(name_starts_with=src_prefix)]
        for blob_name in blob_names:
            data = src_container.get_blob_client(blob_name).download_blob().readall()
            new_name = dest_prefix + blob_name[len(src_prefix):]
            dest_container.get_blob_client(new_name).upload_blob(data, overwrite=True)
        for blob_name in blob_names:
            src_container.delete_blob(blob_name)
        return f"azure://{dest.container}/{dest_prefix.rstrip('/')}"


# ---------------------------------------------------------------------------
# Listing
# ---------------------------------------------------------------------------

def _in_date_range(name: str, date_from: date | None, date_to: date | None) -> bool:
    day = parse_batch_name(name).date()
    if date_from and day < date_from:
        return False
    if date_to and day > date_to:
        return False
    return True


def list_batches(
    status: str = "all",
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict:
    """List pending (staging) and/or ingested (archive) batches."""
    if status not in STATUS_FILTERS:
        raise ValueError("status must be one of pending, ingested, all")
    if date_from and date_to and date_from > date_to:
        raise ValueError("date_from must not be after date_to")
    location = load_location()
    items: list[dict] = []
    sources: list[tuple[str, str]] = []
    if status in ("pending", "all"):
        sources.append(("pending", location))
    if status in ("ingested", "all"):
        sources.append(("ingested", archive_location_for(location)))
    for label, root in sources:
        for batch in store_for(root).list_batches():
            if not _in_date_range(batch["name"], date_from, date_to):
                continue
            items.append({
                "name": batch["name"],
                "created_at": parse_batch_name(batch["name"]).isoformat(),
                "file_count": batch["file_count"],
                "total_bytes": batch["total_bytes"],
                "location": root,
                "status": label,
            })
    items.sort(key=lambda i: i["name"], reverse=True)
    return {"location": location, "count": len(items), "items": items}


# ---------------------------------------------------------------------------
# Populate jobs
# ---------------------------------------------------------------------------

_JOBS_LOCK = threading.Lock()
_JOBS_DIR = Path(get_settings()["populate_jobs_dir"])
_JOB_ID_RE = re.compile(r"^[0-9a-f]{32}$")
INTERRUPTED_MESSAGE = "interrupted by restart"


def _job_path(job_id: str) -> Path | None:
    """Path of a job's file, or None for an id that cannot be a job (keeps paths inside the jobs folder)."""
    return _JOBS_DIR / f"{job_id}.json" if _JOB_ID_RE.match(job_id or "") else None


def _write_job(job: dict) -> None:
    """Write one job atomically (temp file + os.replace), like the settings store."""
    _JOBS_DIR.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=_JOBS_DIR, prefix=".job.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(job, fh, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, _job_path(job["job_id"]))
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _read_job_file(job_id: str) -> dict | None:
    path = _job_path(job_id)
    if path is None or not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def mark_interrupted_jobs() -> int:
    """Call at startup: jobs still queued or running were cut off by a restart. Mark them failed."""
    if not _JOBS_DIR.exists():
        return 0
    marked = 0
    with _JOBS_LOCK:
        for path in _JOBS_DIR.glob("*.json"):
            job = _read_job_file(path.stem)
            if not job or job.get("status") not in ("queued", "running"):
                continue
            for item in job["items"]:
                if item["status"] in ("queued", "running"):
                    item["status"] = "failed"
                    item["message"] = INTERRUPTED_MESSAGE
            job["status"] = "failed"
            job["updated_at"] = datetime.now(timezone.utc).isoformat()
            _write_job(job)
            marked += 1
    return marked


def _redact(text: str) -> str:
    settings = get_settings()
    secrets = [settings.get("neo4j_password", ""), settings.get("api_key", ""),
               os.getenv("AWS_SECRET_ACCESS_KEY", ""), os.getenv("AZURE_STORAGE_CONNECTION_STRING", "")]
    for secret in secrets:
        if secret and len(secret) >= 4:
            text = text.replace(secret, "***")
    return text


def get_job(job_id: str) -> dict | None:
    with _JOBS_LOCK:
        return _read_job_file(job_id)


def _update_job(job_id: str, change: Any) -> None:
    """Read the job file, apply change(job), stamp updated_at and write it back."""
    with _JOBS_LOCK:
        job = _read_job_file(job_id)
        if job is None:
            raise KeyError(job_id)
        change(job)
        job["updated_at"] = datetime.now(timezone.utc).isoformat()
        _write_job(job)


def _set_item(job_id: str, index: int, **fields: Any) -> None:
    def change(job: dict) -> None:
        job["items"][index].update(fields)

    _update_job(job_id, change)


def _set_job_status(job_id: str, status: str) -> None:
    def change(job: dict) -> None:
        job["status"] = status

    _update_job(job_id, change)


def _finalize(job_id: str) -> None:
    def change(job: dict) -> None:
        states = [i["status"] for i in job["items"]]
        if all(s == "ingested" for s in states):
            job["status"] = "completed"
        elif all(s == "failed" for s in states):
            job["status"] = "failed"
        else:
            job["status"] = "completed_with_errors"

    _update_job(job_id, change)


def _run_job(job_id: str, location: str, folders: list[str]) -> None:
    from services.diagnosis_linker import link_diagnoses_from_settings

    _set_job_status(job_id, "running")
    store = store_for(location)
    archive = archive_location_for(location)
    for index, name in enumerate(folders):
        _set_item(job_id, index, status="running")
        try:
            loaded = load_batch_folder(store.loader_path(name))
            # Link before archiving: if linking fails the folder stays in
            # staging, and a retry is safe because every write uses MERGE.
            linked = link_diagnoses_from_settings()
            store.move_batch(name, archive)
            summary = (
                f"Loaded {loaded['records']} records; "
                f"linked {linked['linked']} of {linked['diagnoses']} diagnoses"
            )
            _set_item(job_id, index, status="ingested", message=summary)
        except Exception as exc:  # keep the job going for the other folders
            _set_item(job_id, index, status="failed", message=_redact(f"{type(exc).__name__}: {exc}")[-ERROR_MESSAGE_CHARS:])
    _finalize(job_id)


def start_populate_job(folders: list[str], location: str | None = None) -> dict:
    """Validate pending folders and ingest them in a background thread."""
    if not folders:
        raise ValueError("folders must not be empty")
    location = normalize_location(location) if location else load_location()
    pending = {b["name"] for b in store_for(location).list_batches()}
    unknown = [f for f in folders if f not in pending]
    if unknown:
        raise ValueError(f"Folders are not pending in staging: {', '.join(unknown)}")
    job_id = uuid.uuid4().hex
    now = datetime.now(timezone.utc).isoformat()
    job = {
        "job_id": job_id,
        "status": "queued",
        "location": location,
        "created_at": now,
        "updated_at": now,
        "items": [{"folder": f, "status": "queued", "message": None} for f in folders],
    }
    with _JOBS_LOCK:
        _write_job(job)
    thread = threading.Thread(
        target=_run_job, args=(job_id, location, list(folders)),
        name=f"populate-{job_id[:8]}", daemon=True,
    )
    thread.start()
    return get_job(job_id) or job
