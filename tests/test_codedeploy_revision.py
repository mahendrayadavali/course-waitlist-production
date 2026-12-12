import json

from scripts.codedeploy_revision import build_revision


def test_revision_pins_the_requested_task_definition():
    arn = "arn:aws:ecs:ap-south-1:111:task-definition/course-waitlist-prod:7"
    revision = build_revision(arn, "api", 8080)
    assert revision["revisionType"] == "AppSpecContent"
    appspec = json.loads(revision["appSpecContent"]["content"])
    properties = appspec["Resources"][0]["TargetService"]["Properties"]
    assert properties["TaskDefinition"] == arn
    assert properties["LoadBalancerInfo"] == {"ContainerName": "api", "ContainerPort": 8080}
