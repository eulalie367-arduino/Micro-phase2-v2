import pytest
from services.autoforge.models import Feature, FeatureStatus
from services.autoforge.engine import TaskGraphEngine

def test_engine_validation_no_cycle():
    f1 = Feature(id="f1", name="Feature 1")
    f2 = Feature(id="f2", name="Feature 2", depends_on=["f1"])
    engine = TaskGraphEngine([f1, f2])
    engine.validate()  # Should not raise

def test_engine_validation_cycle():
    f1 = Feature(id="f1", name="Feature 1", depends_on=["f2"])
    f2 = Feature(id="f2", name="Feature 2", depends_on=["f1"])
    engine = TaskGraphEngine([f1, f2])
    with pytest.raises(ValueError, match="Cycle detected"):
        engine.validate()

def test_engine_validation_missing_dep():
    f1 = Feature(id="f1", name="Feature 1", depends_on=["missing"])
    engine = TaskGraphEngine([f1])
    with pytest.raises(ValueError, match="depends on missing feature"):
        engine.validate()

def test_engine_get_ready_tasks():
    f1 = Feature(id="f1", name="Feature 1")
    f2 = Feature(id="f2", name="Feature 2", depends_on=["f1"])
    f3 = Feature(id="f3", name="Feature 3")
    
    engine = TaskGraphEngine([f1, f2, f3])
    
    # Initially f1 and f3 are ready
    ready = engine.get_ready_tasks()
    ids = [f.id for f in ready]
    assert "f1" in ids
    assert "f3" in ids
    assert "f2" not in ids
    
    # Mark f1 as passing
    engine.update_task_status("f1", FeatureStatus.passing)
    
    # Now f2 and f3 are ready
    ready = engine.get_ready_tasks()
    ids = [f.id for f in ready]
    assert "f2" in ids
    assert "f3" in ids

def test_engine_failure_propagation():
    f1 = Feature(id="f1", name="Feature 1")
    f2 = Feature(id="f2", name="Feature 2", depends_on=["f1"])
    f3 = Feature(id="f3", name="Feature 3", depends_on=["f2"])
    
    engine = TaskGraphEngine([f1, f2, f3])
    
    # Mark f1 as failing
    changed = engine.update_task_status("f1", FeatureStatus.failing)
    
    assert "f1" in changed
    assert "f2" in changed
    assert "f3" in changed
    
    assert engine.features["f1"].status == FeatureStatus.failing
    assert engine.features["f2"].status == FeatureStatus.skipped
    assert engine.features["f3"].status == FeatureStatus.skipped
    assert "f1" in engine.features["f2"].notes

def test_engine_priority_sorting():
    f1 = Feature(id="f1", name="Low", priority=1)
    f2 = Feature(id="f2", name="High", priority=10)
    
    engine = TaskGraphEngine([f1, f2])
    ready = engine.get_ready_tasks()
    
    assert ready[0].id == "f2"
    assert ready[1].id == "f1"
