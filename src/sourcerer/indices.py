# sourcerer/indices.py
# Unified v1 index-name constants and builders shared by snapshot and incremental indexing.

FILES_INDEX_PREFIX = "sourcerer-v1-files"
LINES_INDEX_PREFIX = "sourcerer-v1-lines"
REFS_INDEX = "sourcerer-v1-refs"


def files_index(org: str, repo: str) -> str:
    """Return the per-repo files index name with normalized repository identity."""
    return f"{FILES_INDEX_PREFIX}~{org.lower()}~{repo.lower()}"


def lines_index(org: str, repo: str) -> str:
    """Return the per-repo lines index name with normalized repository identity."""
    return f"{LINES_INDEX_PREFIX}~{org.lower()}~{repo.lower()}"
