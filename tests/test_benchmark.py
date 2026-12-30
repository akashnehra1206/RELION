import hashlib
import json

from relion_api.services.benchmark import validate_manifest


def _write_sample(root, content):
    path = root / "samples" / "sample.json"
    path.parent.mkdir(parents=True)
    path.write_text(content, encoding="utf-8")
    return path, hashlib.sha256(content.encode("utf-8")).hexdigest()


def _manifest(path, digest):
    return {
        "sources": [{
            "source_id": "approved-source",
            "license_status": "verified_repository_license",
        }],
        "records": [{
            "source_id": "approved-source",
            "repository_url": "https://github.com/example/reports",
            "commit_sha": "a" * 40,
            "path": "reports/sample.json",
            "local_path": "samples/sample.json",
            "content_sha256": digest,
            "format": "json",
            "framework": "pytest",
            "source_kind": "authored_example",
            "licence_review_status": "approved",
            "sensitive_data_review_status": "approved",
            "label_status": "human_reviewed",
            "primary_category": "locator_ui",
            "partition": "train",
        }],
    }


def test_valid_approved_benchmark_record_passes(tmp_path):
    path, digest = _write_sample(tmp_path, json.dumps({"tests": []}))
    errors = validate_manifest(_manifest(path, digest), tmp_path)
    assert errors == []


def test_hash_mismatch_is_rejected(tmp_path):
    path, _ = _write_sample(tmp_path, json.dumps({"tests": []}))
    errors = validate_manifest(_manifest(path, "0" * 64), tmp_path)
    assert any("SHA-256 mismatch" in error for error in errors)


def test_unapproved_licence_is_rejected(tmp_path):
    path, digest = _write_sample(tmp_path, json.dumps({"tests": []}))
    manifest = _manifest(path, digest)
    manifest["records"][0]["licence_review_status"] = "pending"
    errors = validate_manifest(manifest, tmp_path)
    assert any("licence review is not approved" in error for error in errors)


def test_secret_in_sample_is_rejected(tmp_path):
    content = json.dumps({"error": "api_key=supersecretcredential123"})
    path, digest = _write_sample(tmp_path, content)
    errors = validate_manifest(_manifest(path, digest), tmp_path)
    assert any("credential or secret" in error for error in errors)


def test_path_traversal_is_rejected(tmp_path):
    path, digest = _write_sample(tmp_path, json.dumps({"tests": []}))
    manifest = _manifest(path, digest)
    manifest["records"][0]["local_path"] = "../outside.json"
    errors = validate_manifest(manifest, tmp_path)
    assert any("inside the benchmark directory" in error for error in errors)
