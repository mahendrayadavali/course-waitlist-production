"""Build a CodeDeploy AppSpec revision that pins the ECS service to a given task-definition revision.

Used to roll back: the deploy workflow asks CodeDeploy to shift traffic to the previous revision
with `aws deploy create-deployment --revision file://<output>`.
"""
import argparse
import json
import sys


def build_revision(task_definition_arn: str, container: str, port: int) -> dict:
    appspec = {
        "version": "0.0",
        "Resources": [{
            "TargetService": {
                "Type": "AWS::ECS::Service",
                "Properties": {
                    "TaskDefinition": task_definition_arn,
                    "LoadBalancerInfo": {"ContainerName": container, "ContainerPort": port},
                },
            }
        }],
    }
    return {"revisionType": "AppSpecContent", "appSpecContent": {"content": json.dumps(appspec)}}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-definition-arn", required=True)
    parser.add_argument("--container", default="api")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump(build_revision(args.task_definition_arn, args.container, args.port), handle, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
