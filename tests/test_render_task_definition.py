import pytest

from scripts.render_task_definition import render


def _described():
    return {
        "taskDefinitionArn": "arn:aws:ecs:r:1:task-definition/fam:3",
        "revision": 3, "status": "ACTIVE", "registeredAt": "2026-01-01",
        "family": "fam", "cpu": "256", "memory": "512", "networkMode": "awsvpc",
        "requiresCompatibilities": ["FARGATE"], "executionRoleArn": "arn:exec",
        "containerDefinitions": [{"name": "migration", "image": "old:1", "essential": True}],
    }


def test_render_replaces_image_and_drops_read_only_fields():
    rendered = render(_described(), "migration", "new:2")
    assert rendered["containerDefinitions"][0]["image"] == "new:2"
    assert "revision" not in rendered and "status" not in rendered and "registeredAt" not in rendered
    assert rendered["family"] == "fam"


def test_render_rejects_unknown_container():
    with pytest.raises(ValueError):
        render(_described(), "api", "new:2")
