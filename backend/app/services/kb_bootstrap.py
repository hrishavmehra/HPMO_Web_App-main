"""Read-only ChromaDB restoration and validation helpers for stateless cloud deployments."""

import shutil
import sqlite3
import tarfile
import tempfile
from pathlib import Path, PurePosixPath
from typing import Optional

import httpx

from app.core.logging import get_logger

logger = get_logger(__name__)


def _safe_extract_chroma_tar(archive_path: Path, target_dir: Path) -> None:
    """Safely extract a ChromaDB tar.gz archive into target_dir without path traversal."""
    target_dir.mkdir(parents=True, exist_ok=True)
    resolved_target = target_dir.resolve()

    with tarfile.open(archive_path, "r:gz") as tar:
        members = tar.getmembers()
        if not members:
            raise RuntimeError(f"Archive '{archive_path.name}' is empty.")

        for member in members:
            raw_parts = PurePosixPath(member.name).parts
            if not raw_parts:
                continue
            if any(part in ("..", "") and idx > 0 for idx, part in enumerate(raw_parts)):
                raise RuntimeError(f"Unsafe path in archive: {member.name}")
            if member.name.startswith("/") or member.name.startswith("\\"):
                raise RuntimeError(f"Absolute path not permitted in archive: {member.name}")
            if member.issym() or member.islnk():
                raise RuntimeError(f"Symlink entries not permitted in archive: {member.name}")

            # Strip optional leading 'chroma_db' folder so chroma.sqlite3 lands directly in target_dir
            rel_parts = raw_parts[1:] if raw_parts[0] == "chroma_db" else raw_parts
            if not rel_parts:
                continue

            dest_path = (resolved_target / Path(*rel_parts)).resolve()
            if resolved_target != dest_path and resolved_target not in dest_path.parents:
                raise RuntimeError(f"Path traversal detected for archive member: {member.name}")

            if member.isdir():
                dest_path.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                dest_path.parent.mkdir(parents=True, exist_ok=True)
                extracted = tar.extractfile(member)
                if extracted is None:
                    continue
                with extracted, dest_path.open("wb") as out_fh:
                    shutil.copyfileobj(extracted, out_fh)


def _download_archive(archive_url: str, dest_file: Path, timeout_seconds: int = 120) -> None:
    """Download a packaged ChromaDB tar.gz archive from an external URL."""
    logger.info("Downloading ChromaDB archive", extra={"extra_fields": {"url": archive_url}})
    with httpx.stream("GET", archive_url, follow_redirects=True, timeout=timeout_seconds) as resp:
        resp.raise_for_status()
        with dest_file.open("wb") as fh:
            for chunk in resp.iter_bytes(chunk_size=65536):
                fh.write(chunk)


def ensure_chromadb_restored(
    target_dir: Path,
    bundle_path: Optional[Path] = None,
    archive_url: Optional[str] = None,
) -> bool:
    """Restore the read-only ChromaDB directory if missing. Returns True if restoration ran."""
    sqlite_file = target_dir / "chroma.sqlite3"
    if sqlite_file.exists():
        return False

    if archive_url and archive_url.strip():
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_archive = Path(tmpdir) / "chroma_db_bundle.tar.gz"
            _download_archive(archive_url.strip(), tmp_archive)
            _safe_extract_chroma_tar(tmp_archive, target_dir)
    elif bundle_path is not None and bundle_path.exists():
        logger.info(
            "Restoring ChromaDB from packaged read-only bundle",
            extra={
                "extra_fields": {
                    "bundle": bundle_path.name,
                    "target_dir": str(target_dir),
                }
            },
        )
        _safe_extract_chroma_tar(bundle_path, target_dir)
    else:
        return False

    if not sqlite_file.exists():
        raise RuntimeError(
            f"ChromaDB restoration finished, but '{sqlite_file}' was not found."
        )
    return True


def verify_collection_exists_readonly(sqlite_file: Path, collection_name: str) -> None:
    """Verify via read-only SQLite query that the expected collection exists before LangChain connects.

    Prevents `langchain_chroma.Chroma` from silently initializing an empty collection if
    `collection_name` is missing or misconfigured.
    """
    if not sqlite_file.exists():
        raise RuntimeError(f"ChromaDB SQLite file does not exist at '{sqlite_file}'.")

    uri = f"file:{sqlite_file.resolve().as_posix()}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=5.0)
        try:
            row = conn.execute(
                "SELECT id, name FROM collections WHERE name = ?",
                (collection_name,),
            ).fetchone()
        finally:
            conn.close()
    except sqlite3.Error as exc:
        raise RuntimeError(
            f"Failed to inspect ChromaDB SQLite metadata at '{sqlite_file}': {exc}"
        ) from exc

    if row is None:
        raise RuntimeError(
            f"ChromaDB collection '{collection_name}' does not exist in '{sqlite_file}'. "
            "Refusing to create a new empty collection."
        )
