"""Validate locally acquired REL-008 benchmark artifacts before they enter the corpus.

The utility is deliberately offline: it never fetches external content. Acquire a file
from a pinned source, review its licence and sensitive-data exposure, then register it
in benchmark_manifest.json. This keeps network acquisition and trust decisions explicit.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any
from defusedxml import ElementTree

ALLOWED_FORMATS = {"json", "xml", "trx"}
ALLOWED_SOURCE_KINDS = {"observed_ci", "authored_example", "synthetic"}
ALLOWED_LABEL_STATUSES = {"unlabelled", "machine_suggested", "human_reviewed"}
ALLOWED_PARTITIONS = {"train", "validation", "holdout"}
SECRET_PATTERNS = (
    re.compile(r"(?i)(api[_-]?key|access[_-]?token|client[_-]?secret|password)\s*[:=]\s*['\"]?[^\s,'\"}]{8,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"(?i)-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"(?i)authorization\s*:\s*bearer\s+[A-Za-z0-9._~+/-]{16,}"),
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_sample_path(root: Path, relative_path: str) -> Path:
    candidate = (root / relative_path).resolve()
    resolved_root = root.resolve()
    if candidate == resolved_root or resolved_root not in candidate.parents:
        raise ValueError("sample path must remain inside the benchmark directory")
    if not candidate.is_file():
        raise ValueError("sample file does not exist")
    return candidate


def _validate_content(path: Path, file_format: str) -> str | None:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return "file is not valid UTF-8 text"

    if file_format == "json":
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            return f"invalid JSON: {exc.msg}"
    elif file_format in {"xml", "trx"}:
        try:
            ElementTree.fromstring(text)
        except ElementTree.ParseError as exc:
            return f"invalid XML: {exc}"
    else:
        return f"unsupported format: {file_format}"

    for pattern in SECRET_PATTERNS:
        if pattern.search(text):
            return "possible credential or secret detected"
    return None


def validate_manifest(manifest: dict[str, Any], benchmark_root: Path) -> list[str]:
    errors: list[str] = []
    sources = {item.get("source_id"): item for item in manifest.get("sources", [])}
    records = manifest.get("records", [])
    seen: set[tuple[str, str, str]] = set()

    if not isinstance(records, list):
        return ["manifest records must be a list"]

    for index, record in enumerate(records):
        prefix = f"records[{index}]"
        source_id = record.get("source_id")
        source = sources.get(source_id)
        if source is None:
            errors.append(f"{prefix}: unknown source_id {source_id!r}")
            continue

        for field in ("repository_url", "commit_sha", "path", "content_sha256",
                      "format", "framework", "source_kind", "licence_review_status",
                      "sensitive_data_review_status", "label_status", "partition"):
            if not record.get(field):
                errors.append(f"{prefix}: missing {field}")

        if source.get("license_status") not in {
            "verified_repository_license", "license_file_present_review_required"
        }:
            errors.append(f"{prefix}: source licence is not cleared for acquisition")
        if record.get("licence_review_status") != "approved":
            errors.append(f"{prefix}: licence review is not approved")
        if record.get("sensitive_data_review_status") != "approved":
            errors.append(f"{prefix}: sensitive-data review is not approved")
        if record.get("source_kind") not in ALLOWED_SOURCE_KINDS:
            errors.append(f"{prefix}: invalid source_kind")
        if record.get("label_status") not in ALLOWED_LABEL_STATUSES:
            errors.append(f"{prefix}: invalid label_status")
        if record.get("partition") not in ALLOWED_PARTITIONS:
            errors.append(f"{prefix}: invalid partition")
        if record.get("format") not in ALLOWED_FORMATS:
            errors.append(f"{prefix}: unsupported format")

        key = (str(source_id), str(record.get("commit_sha")), str(record.get("path")))
        if key in seen:
            errors.append(f"{prefix}: duplicate source/commit/path record")
        seen.add(key)

        try:
            sample_path = _safe_sample_path(benchmark_root, str(record.get("local_path", "")))
        except (ValueError, OSError) as exc:
            errors.append(f"{prefix}: {exc}")
            continue

        expected_hash = str(record.get("content_sha256", "")).lower()
        actual_hash = sha256_file(sample_path)
        if expected_hash != actual_hash:
            errors.append(f"{prefix}: content SHA-256 mismatch")
        content_error = _validate_content(sample_path, str(record.get("format", "")))
        if content_error:
            errors.append(f"{prefix}: {content_error}")

        category = record.get("primary_category")
        if record.get("label_status") == "human_reviewed" and not category:
            errors.append(f"{prefix}: human-reviewed label requires primary_category")
        if category and category not in {
            "application_defect", "locator_ui", "network_api", "environment",
            "test_script", "test_data", "performance", "authentication", "assertion", "unknown"
        }:
            errors.append(f"{prefix}: unknown primary_category {category!r}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("tests/fixtures/failure_intelligence/benchmark"),
        help="benchmark directory containing manifest.json and acquired samples",
    )
    args = parser.parse_args()
    manifest_path = args.root / "manifest.json"
    if not manifest_path.is_file():
        print(f"ERROR: manifest not found: {manifest_path}", file=sys.stderr)
        return 2
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read manifest: {exc}", file=sys.stderr)
        return 2

    errors = validate_manifest(manifest, args.root)
    if errors:
        print(f"Benchmark validation failed: {len(errors)} issue(s)")
        for error in errors:
            print(f"- {error}")
        return 1
    print(f"Benchmark validation passed: {len(manifest.get('records', []))} record(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
