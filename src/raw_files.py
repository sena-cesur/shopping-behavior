"""Find JSON files in data/raw, whether they are loose files or still zipped."""
import json
import re
import zipfile
from pathlib import Path

# Direct messages are not part of this project, so these files are never opened.
MESSAGES = re.compile(r"(^|/)(messages/|message_\d+\.json$)", re.IGNORECASE)
MAC_JUNK = re.compile(r"(^|/)(__MACOSX/|\._)")     # side files macOS adds to zips


def iter_members(raw_dir):
    """Yield (path, read_bytes) for every file under raw_dir, looking inside zips."""
    for path in sorted(Path(raw_dir).rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as archive:
                for name in archive.namelist():
                    if not name.endswith("/") and not MESSAGES.search(name) and not MAC_JUNK.search(name):
                        yield name, lambda a=archive, n=name: a.read(n)
        elif not MESSAGES.search(path.relative_to(raw_dir).as_posix()):
            yield path.relative_to(raw_dir).as_posix(), path.read_bytes


def load_json(name, read_bytes):
    """Parse one JSON file; warn and return None if it is broken."""
    try:
        return json.loads(read_bytes().decode("utf-8-sig"))
    except ValueError:
        print(f"WARNING: could not read {Path(name).name} as JSON, skipped")
        return None
