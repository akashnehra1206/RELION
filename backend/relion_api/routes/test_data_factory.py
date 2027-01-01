"""Project-scoped Test Data Factory API."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from relion_api.contracts.test_data_factory import (
    TestDataFieldDefinition,
    TestDataRecordResponse,
    TestDataSetCreateRequest,
    TestDataSetResponse,
    TestDataSetStatus,
)
from relion_api.db.models import Project, TestDataRecord, TestDataSet
from relion_api.db.session import get_db
from relion_api.services.test_data_factory import generate_dataset
from relion_api.services.test_data_exporters import (
    FORMAT_FRAMEWORKS,
    TestDataExportFormat,
    render_dataset_export,
)

router = APIRouter(prefix="/test-data/datasets", tags=["test-data-factory"])


def _dataset_response(dataset: TestDataSet) -> TestDataSetResponse:
    return TestDataSetResponse(
        id=dataset.id,
        project_slug=dataset.project.slug,
        name=dataset.name,
        description=dataset.description,
        framework=dataset.framework,
        status=TestDataSetStatus(dataset.status),
        fields=dataset.schema_json,
        target_record_count=dataset.target_record_count,
        record_count=dataset.record_count,
        seed=dataset.seed,
        tags=dataset.tags or [],
        metadata=dataset.metadata_json or {},
        created_at=dataset.created_at.isoformat(),
        updated_at=dataset.updated_at.isoformat(),
    )


@router.post("", response_model=TestDataSetResponse, status_code=status.HTTP_201_CREATED)
def create_dataset(request: TestDataSetCreateRequest, db: Session = Depends(get_db)):
    project = db.scalar(select(Project).where(Project.slug == request.project_slug))
    if project is None:
        project = Project(slug=request.project_slug, display_name=request.project_slug)
        db.add(project)
        db.flush()

    dataset = TestDataSet(
        project_id=project.id,
        name=request.name,
        description=request.description,
        framework=request.framework.value,
        status=TestDataSetStatus.DRAFT.value,
        schema_json=[field.model_dump(mode="json") for field in request.fields],
        target_record_count=request.target_record_count,
        record_count=0,
        seed=request.seed,
        tags=request.tags,
        metadata_json={
            "data_class": "synthetic",
            "data_origin": "relion_test_data_factory",
            "generator_version": "1.0.0",
        },
    )
    db.add(dataset)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "A dataset with this name already exists in the project.") from exc
    db.refresh(dataset)
    return _dataset_response(dataset)


@router.get("", response_model=list[TestDataSetResponse])
def list_datasets(
    project_slug: str | None = None,
    dataset_status: TestDataSetStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    query = select(TestDataSet).join(Project).options(selectinload(TestDataSet.project))
    if project_slug:
        query = query.where(Project.slug == project_slug)
    if dataset_status:
        query = query.where(TestDataSet.status == dataset_status.value)
    rows = db.scalars(
        query.order_by(TestDataSet.updated_at.desc(), TestDataSet.id.desc())
        .offset(offset).limit(limit)
    ).all()
    return [_dataset_response(row) for row in rows]


@router.get("/{dataset_id}", response_model=TestDataSetResponse)
def get_dataset(dataset_id: int, db: Session = Depends(get_db)):
    dataset = db.scalar(
        select(TestDataSet).options(selectinload(TestDataSet.project))
        .where(TestDataSet.id == dataset_id)
    )
    if dataset is None:
        raise HTTPException(404, "Dataset not found")
    return _dataset_response(dataset)


@router.post("/{dataset_id}/generate", response_model=TestDataSetResponse)
def generate_dataset_records(dataset_id: int, db: Session = Depends(get_db)):
    dataset = db.scalar(
        select(TestDataSet).options(selectinload(TestDataSet.project))
        .where(TestDataSet.id == dataset_id)
        .with_for_update()
    )
    if dataset is None:
        raise HTTPException(404, "Dataset not found")
    if dataset.status == TestDataSetStatus.ARCHIVED.value:
        raise HTTPException(409, "Archived datasets cannot be generated.")

    try:
        generated = generate_dataset(
            fields=[TestDataFieldDefinition.model_validate(field) for field in dataset.schema_json],
            record_count=dataset.target_record_count,
            seed=dataset.seed,
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(422, f"Dataset definition cannot be generated: {exc}") from exc

    try:
        db.query(TestDataRecord).filter(TestDataRecord.dataset_id == dataset.id).delete(
            synchronize_session=False
        )
        db.add_all([
            TestDataRecord(
                dataset_id=dataset.id,
                record_index=index,
                data_json=record,
            )
            for index, record in enumerate(generated.records)
        ])
        dataset.record_count = len(generated.records)
        dataset.seed = generated.seed
        dataset.status = TestDataSetStatus.READY.value
        dataset.metadata_json = {
            **(dataset.metadata_json or {}),
            **generated.provenance,
        }
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(dataset)
    return _dataset_response(dataset)


@router.get("/{dataset_id}/records", response_model=list[TestDataRecordResponse])
def list_dataset_records(
    dataset_id: int,
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    if db.scalar(select(TestDataSet.id).where(TestDataSet.id == dataset_id)) is None:
        raise HTTPException(404, "Dataset not found")
    rows = db.scalars(
        select(TestDataRecord)
        .where(TestDataRecord.dataset_id == dataset_id)
        .order_by(TestDataRecord.record_index)
        .offset(offset).limit(limit)
    ).all()
    return [
        TestDataRecordResponse(
            id=row.id,
            dataset_id=row.dataset_id,
            record_index=row.record_index,
            data=row.data_json,
            created_at=row.created_at.isoformat(),
        )
        for row in rows
    ]



@router.get("/{dataset_id}/export")
def export_dataset_records(
    dataset_id: int,
    export_format: TestDataExportFormat = Query(alias="format"),
    db: Session = Depends(get_db),
):
    """Download persisted dataset records in a framework-specific fixture format."""
    dataset = db.scalar(
        select(TestDataSet)
        .options(selectinload(TestDataSet.project))
        .where(TestDataSet.id == dataset_id)
    )
    if dataset is None:
        raise HTTPException(404, "Dataset not found")
    if dataset.status != TestDataSetStatus.READY.value or dataset.record_count < 1:
        raise HTTPException(409, "Generate the dataset before exporting it.")

    expected_framework = FORMAT_FRAMEWORKS[export_format]
    if dataset.framework != expected_framework:
        raise HTTPException(
            422,
            f"Export format {export_format.value!r} requires framework "
            f"{expected_framework!r}; dataset targets {dataset.framework!r}.",
        )

    records = db.scalars(
        select(TestDataRecord)
        .where(TestDataRecord.dataset_id == dataset_id)
        .order_by(TestDataRecord.record_index)
    ).all()
    if len(records) != dataset.record_count:
        raise HTTPException(409, "Persisted record count does not match the dataset definition.")

    rendered = render_dataset_export(dataset, records, export_format)
    metadata = dataset.metadata_json or {}
    return Response(
        content=rendered.content,
        media_type=rendered.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{rendered.filename}"',
            "X-RELION-Data-Class": str(metadata.get("data_class", "synthetic")),
            "X-RELION-Data-Origin": str(
                metadata.get("data_origin", "relion_test_data_factory")
            ),
            "X-RELION-Generator-Version": str(metadata.get("generator_version", "unknown")),
        },
    )
