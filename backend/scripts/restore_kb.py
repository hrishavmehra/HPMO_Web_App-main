"""Build/startup helper script to restore and validate the packaged HPMO ChromaDB collection."""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.core.logging import configure_logging, get_logger  # noqa: E402
from app.services.kb_bootstrap import ensure_chromadb_restored  # noqa: E402
from app.services.vector_store_service import get_vector_store_service  # noqa: E402


def main() -> int:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger("restore_kb")

    target_dir = settings.chroma_dir_path
    bundle_path = settings.chroma_bundle_file
    archive_url = settings.chroma_archive_url

    restored = ensure_chromadb_restored(
        target_dir=target_dir,
        bundle_path=bundle_path,
        archive_url=archive_url,
    )
    if restored:
        logger.info(
            "ChromaDB bundle restored",
            extra={"extra_fields": {"target_dir": str(target_dir)}},
        )
    else:
        logger.info(
            "ChromaDB directory already present",
            extra={"extra_fields": {"target_dir": str(target_dir)}},
        )

    count = get_vector_store_service().get_indexed_count()
    logger.info(
        "ChromaDB knowledge base verified",
        extra={
            "extra_fields": {
                "collection": settings.chroma_collection_name,
                "records": count,
            }
        },
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
