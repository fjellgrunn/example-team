"""Native command line. JSON on stdout is shared by all three implementations."""

import json
import sys

from fjell_types import decode
from team import fixture, run


def main(option: str) -> None:
    if option == "files":
        from files import exercise

        output = exercise()
    else:
        if option == "--json":
            request = decode(sys.stdin.read())
        elif option in ("demo", "team"):
            request = fixture("demo")
        else:
            request = {"task": option}
        output = run(request)
    print(json.dumps(output, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "demo")
