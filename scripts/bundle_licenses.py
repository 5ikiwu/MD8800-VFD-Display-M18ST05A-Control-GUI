"""Copy upstream license files from the exact packages used in a Windows bundle."""

import sys
from importlib.metadata import distributions
from pathlib import Path
from shutil import copyfile

destination = Path(sys.argv[1])
for package in distributions():
    name = package.metadata["Name"]
    for entry in package.files or ():
        if not any(
            part.lower().startswith(("license", "copying", "notice"))
            for part in entry.parts
        ):
            continue
        source = entry.locate()
        if not source.is_file():
            continue
        output = destination / name / entry.name
        output.parent.mkdir(exist_ok=True, parents=True)
        copyfile(source, output)

for name in ("LICENSE_PYTHON.txt", "LICENSE.txt", "LICENSE"):
    source = Path(sys.base_prefix) / name
    if source.is_file():
        destination.mkdir(exist_ok=True, parents=True)
        copyfile(source, destination / "Python-License.txt")
        break
