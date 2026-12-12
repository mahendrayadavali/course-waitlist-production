"""Render a new ECS task-definition revision from an existing one with a different container image.

Used by the deploy workflow so the migration task and the API service always run the tested image.
Only the fields accepted by RegisterTaskDefinition are kept, so describe output can be re-registered.
"""
import argparse
import json
import sys

REGISTER_KEYS = {
    "family", "taskRoleArn", "executionRoleArn", "networkMode", "containerDefinitions", "volumes",
    "placementConstraints", "requiresCompatibilities", "cpu", "memory", "runtimePlatform",
    "ephemeralStorage", "pidMode", "ipcMode", "proxyConfiguration", "inferenceAccelerators",
}


def render(task_definition: dict, container: str, image: str) -> dict:
    rendered = {key: value for key, value in task_definition.items() if key in REGISTER_KEYS}
    matches = [c for c in rendered["containerDefinitions"] if c["name"] == container]
    if len(matches) != 1:
        raise ValueError(f"expected exactly one container named {container!r}, found {len(matches)}")
    matches[0]["image"] = image
    return rendered


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="describe-task-definition JSON (taskDefinition object)")
    parser.add_argument("--container", required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    with open(args.input, encoding="utf-8") as handle:
        task_definition = json.load(handle)
    rendered = render(task_definition, args.container, args.image)
    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump(rendered, handle, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
