"""Prepare the implementation and SDK selected by the v3 plugin."""
import json
from pathlib import Path
import shutil
import sys
import tempfile

# The plugin reuses this checkout and rejects untracked files outside build/.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.prepare import require, stage_inputs


def prepare_context(source, context, sdk, checkout, pin):
    if source != context:
        # External inputs stay untouched. Ignore prebuilt SDKs even in local exports.
        ignored = shutil.ignore_patterns(".git", ".gradle", ".nanofaas", ".venv", "__pycache__",
                                         "node_modules", "dist", "build", "target", "vendor", "sdk.tgz")
        shutil.copytree(source, context, dirs_exist_ok=True, symlinks=True, ignore=ignored)
        require(not any(path.is_symlink() for path in context.rglob("*")), "Linked external input")
    with tempfile.TemporaryDirectory() as work:
        stage_inputs(context, sdk, checkout, pin, {}, Path(work))


if __name__ == "__main__":
    source, context, sdk, checkout, pin = sys.argv[1:]
    prepare_context(Path(source), Path(context), sdk, Path(checkout), json.loads(pin))
