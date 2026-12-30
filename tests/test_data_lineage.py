from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from relion_api.db.base import Base
from relion_api.routes.executions import quality_lab_data_inventory, quality_lab_overview
from relion_api.services.normalizer import normalize_junit_xml
from relion_api.services.persistence import persist_report


def test_data_classes_are_persisted_and_separately_reported():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    raw = b'<testsuite name="lineage" tests="2" failures="1"><testcase name="ok"/><testcase name="bad"><failure message="known failure"/></testcase></testsuite>'
    base_report = normalize_junit_xml(raw, filename="lineage.xml")

    with Session(engine) as db:
        real_report = base_report.model_copy(update={
            "metadata": {"data_class": "real", "environment": "development", "data_origin": "manual_upload"}
        })
        synthetic_report = base_report.model_copy(update={
            "metadata": {"data_class": "synthetic", "environment": "development", "data_origin": "generated_fixture"}
        })
        real_execution, real_created = persist_report(db, real_report, raw)
        synthetic_execution, synthetic_created = persist_report(db, synthetic_report, raw)

        assert real_created is True
        assert synthetic_created is True
        assert real_execution.id != synthetic_execution.id

        inventory = quality_lab_data_inventory(db)
        assert inventory["total_executions"] == 2
        assert inventory["data_classes"] == {
            "benchmark": 0, "synthetic": 1, "real": 1, "legacy_unclassified": 0
        }
        assert inventory["environments"] == {"development": 2}
        assert inventory["origins"] == {"manual_upload": 1, "generated_fixture": 1}

        synthetic_overview = quality_lab_overview(
            project=None, framework=None, status=None, branch=None,
            date_from=None, date_to=None, data_class="synthetic",
            environment=None, db=db,
        )
        assert synthetic_overview["summary"]["executions"] == 1
        assert synthetic_overview["summary"]["tests"] == 2
        assert synthetic_overview["summary"]["failed"] == 1
