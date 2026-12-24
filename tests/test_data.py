import shutil
from pathlib import Path

import pytest
import yaml

from recycling.adapters.registry import ADAPTERS
from recycling.data import DEFAULT_DATA_DIR, DataError, load


def copy_data(tmp_path: Path) -> Path:
    dst = tmp_path / "data"
    shutil.copytree(DEFAULT_DATA_DIR, dst)
    return dst


def edit(path: Path, fn):
    doc = yaml.safe_load(path.read_text())
    fn(doc)
    path.write_text(yaml.safe_dump(doc))


def test_shipped_data_is_valid():
    data = load(known_adapters=set(ADAPTERS))
    assert len(data.services) >= 5
    assert data.service_for_gss("E07000008").id == "greater-cambridge"
    assert data.service_for_gss("E07000012").id == "greater-cambridge"


def test_every_plastic_material_has_polymer_or_is_listed_without():
    data = load(known_adapters=set(ADAPTERS))
    plastics = [m for m in data.materials.values() if m.category == "plastic"]
    assert plastics
    assert all(m.polymer_list for m in plastics)


def test_unknown_rule_material_is_rejected(tmp_path):
    d = copy_data(tmp_path)
    edit(d / "services/bexley.yaml", lambda doc: doc["rules"].update({"nope": {"route": "general-waste"}}))
    with pytest.raises(DataError) as e:
        load(d, known_adapters=set(ADAPTERS))
    assert any("unknown material 'nope'" in m for m in e.value.errors)


def test_questionnaire_dangling_next_is_rejected(tmp_path):
    d = copy_data(tmp_path)
    edit(d / "questionnaire.yaml", lambda doc: doc["nodes"]["glass"]["answers"].append({"label": "x", "next": "missing"}))
    with pytest.raises(DataError) as e:
        load(d, known_adapters=set(ADAPTERS))
    assert any("unknown node 'missing'" in m for m in e.value.errors)


def test_questionnaire_category_mismatch_is_rejected(tmp_path):
    d = copy_data(tmp_path)
    edit(d / "questionnaire.yaml", lambda doc: doc["nodes"]["glass"]["answers"].append({"label": "x", "result": "food-can"}))
    with pytest.raises(DataError) as e:
        load(d, known_adapters=set(ADAPTERS))
    assert any("has category 'tin' but sits under branch 'glass'" in m for m in e.value.errors)


def test_questionnaire_cycle_is_rejected(tmp_path):
    d = copy_data(tmp_path)
    edit(d / "questionnaire.yaml", lambda doc: doc["nodes"]["glass"]["answers"].append({"label": "back", "next": "start"}))
    with pytest.raises(DataError) as e:
        load(d, known_adapters=set(ADAPTERS))
    assert any("cycle" in m for m in e.value.errors)


def test_unreachable_node_is_rejected(tmp_path):
    d = copy_data(tmp_path)
    edit(d / "questionnaire.yaml", lambda doc: doc["nodes"].update({"orphan": {"question": "?", "answers": [{"label": "a", "result": "glass-jar"}]}}))
    with pytest.raises(DataError) as e:
        load(d, known_adapters=set(ADAPTERS))
    assert any("'orphan' is unreachable" in m for m in e.value.errors)


def test_duplicate_gss_is_rejected(tmp_path):
    d = copy_data(tmp_path)
    edit(d / "services/cardiff.yaml", lambda doc: doc["councils"].append({"gss": "E09000004", "name": "dup"}))
    with pytest.raises(DataError) as e:
        load(d, known_adapters=set(ADAPTERS))
    assert any("already used by" in m for m in e.value.errors)


def test_unknown_adapter_is_rejected(tmp_path):
    d = copy_data(tmp_path)
    edit(d / "services/bexley.yaml", lambda doc: doc["lookup"].update({"adapter": "nope"}))
    with pytest.raises(DataError) as e:
        load(d, known_adapters=set(ADAPTERS))
    assert any("unknown adapter 'nope'" in m for m in e.value.errors)


def test_polymer_on_non_plastic_is_rejected(tmp_path):
    d = copy_data(tmp_path)
    edit(d / "materials.yaml", lambda doc: doc["glass-jar"].update({"polymer": "PET"}))
    with pytest.raises(DataError):
        load(d, known_adapters=set(ADAPTERS))
