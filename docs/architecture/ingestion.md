# RELION ingestion architecture

## First-class sources
1. GitHub Actions artifacts: pull workflow metadata and report artifacts.
2. GitHub repository files: pull report files pinned to commit/blob identity.
3. Manual upload: JSON and JUnit XML first; retain original file and metadata.
4. RELION Local Agent: background monitor and CLI, both using one shared engine.

## Common processing path
Source adapter -> safe parsing -> framework-specific adapter -> canonical ReportEnvelope -> deduplication -> persistence -> intelligence modules.

## Provenance
Every execution must retain source type, source reference, project, framework, original filename, source commit/run metadata where applicable, ingestion timestamp, and content hash.

## Failure integrity
Do not rewrite failed test outcomes. Report ingestion success/failure is separate from test execution status. Keep failure messages and diagnostic evidence.

## Deduplication
Use a source-independent execution fingerprint where reliable (framework/project + run metadata + report content hash). Preserve source observations separately so the same execution arriving through push and pull is not counted twice.
