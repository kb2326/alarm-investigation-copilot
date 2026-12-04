from alarm_api_simulator.data.catalog import ASSETS, search_assets


def test_every_related_id_exists() -> None:
    assert all(rid in ASSETS for a in ASSETS.values() for rid, _ in a.related)


def test_sixteen_assets_across_three_sites() -> None:
    assert len(ASSETS) == 16
    assert {a.site for a in ASSETS.values()} == {"EastRefinery", "NorthPlant", "SouthPlant"}


def test_token_match_does_not_confuse_101_with_1010() -> None:
    ids = [a.asset_id for a, _ in search_assets("pump 101", None, None, 10)]
    assert ids[0] == "BFP-101"
    assert "BFP-102" not in ids


def test_search_by_asset_id() -> None:
    assert search_assets("bfp-102", None, None, 10)[0][0].asset_id == "BFP-102"
