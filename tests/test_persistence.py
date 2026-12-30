from relion_api.db.base import Base
from relion_api.db.models import Execution, IngestionObservation
from relion_api.services.normalizer import normalize_junit_xml
from relion_api.services.persistence import persist_report
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session


def test_persist_and_deduplicate_report():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    raw = b'<testsuite name="suite" tests="2" failures="1"><testcase name="ok"/><testcase name="bad"><failure message="real failure">AssertionError</failure></testcase></testsuite>'
    report = normalize_junit_xml(raw, "junit.xml")
    with Session(engine) as db:
        first, created = persist_report(db, report, raw)
        assert created is True
        assert first.failed == 1
        second, created_again = persist_report(db, report, raw)
        assert created_again is False
        assert second.id == first.id
        assert len(db.scalars(select(Execution)).all()) == 1
        assert len(db.scalars(select(IngestionObservation)).all()) == 1
        assert second.tests[1].status == "failed"
        assert "AssertionError" in second.tests[1].stack_trace
