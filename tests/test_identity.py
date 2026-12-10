from quant90.identity.resolve import Resolver, normalise
from quant90.storage.db import ProviderIdMap


def test_normalise():
    assert normalise("Bayern München") == "bayern munchen"
    assert normalise("Newcastle United FC") == "newcastle united"
    assert normalise("Atalanta BC (ITA)") == "atalanta bc"


def test_alias_exact_and_unresolved(session):
    r = Resolver(session, aliases={normalise("Manchester City"): "Man City"})
    a = r.team("football_data_uk", "Man City")
    assert r.team("openfootball", "Manchester City", "ENG", must_match=True) == a
    assert r.team("statsbomb", "Man City FC") == a  # exact after normalisation
    u = r.team("openfootball", "Totally Unknown FC", "ENG", must_match=True)
    assert u != a and r.report and r.report[0]["name"] == "Totally Unknown FC"
    m = session.query(ProviderIdMap).filter_by(provider="openfootball", provider_key="Totally Unknown FC").one()
    assert m.method == "unresolved" and m.confidence == 0.0


def test_reviewed_alias_outside_coverage_is_not_unresolved(session):
    r = Resolver(session, aliases={normalise("Blackburn Rovers"): "Blackburn"})
    r.team("statsbomb", "Blackburn Rovers", "England", must_match=True)
    assert not r.report
