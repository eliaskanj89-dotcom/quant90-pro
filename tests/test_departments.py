import importlib

from quant90.departments import COVERAGE, DEPARTMENTS
from quant90.services import rights


def test_every_department_module_exists_and_the_six_departments_are_present():
    assert list(DEPARTMENTS) == ["Q90 Quant", "Q90 Fundamentals", "Q90 Market", "Q90 Behavioral", "Q90 Risk", "Q90 Verification"]
    for d in DEPARTMENTS.values():
        for m in d["modules"]:
            importlib.import_module(m)


def test_coverage_separates_implemented_from_planned_and_rights_registry_is_complete():
    assert {c["status"] for c in COVERAGE} <= {"implemented", "partial", "planned"}
    assert any(c["status"] == "planned" for c in COVERAGE)
    for sid in ("football_data_uk", "clubelo", "statsbomb_open", "tennis_mcp", "the_odds_api", "nflverse", "f1db"):
        assert sid in rights.REGISTRY
    assert rights.rights_for("anything_else").status == "unknown" and not rights.commercial_ok("anything_else")
