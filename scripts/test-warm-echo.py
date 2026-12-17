"""Check the real service task graph before running native AOT in CI."""
from pathlib import Path
import subprocess
from zipfile import ZipFile


SERVICE = Path(__file__).resolve().parents[1] / "services/java/warm-echo"

with ZipFile(SERVICE / "build/libs/app.jar") as jar:
    generated = [entry for entry in jar.namelist() if entry.endswith("__ApplicationContextInitializer.class")]
    if generated:
        raise SystemExit(f"JVM jar contains Spring AOT output: {generated}")

for mode, task, expected in (
    ("jvm", "bootJar", False),
    ("native", "nativeCompile", True),
    (None, "nativeCompile", True),
):
    args = ["./gradlew", "--max-workers=2", "--console=plain", "--dry-run", task]
    if mode:
        args.append(f"-PnanofaasRecipeBuildMode={mode}")
    output = subprocess.check_output(args, cwd=SERVICE, text=True)
    tasks = {line.split()[0] for line in output.splitlines() if line.startswith(":")}
    if f":{task}" not in tasks or (":processAot" in tasks) != expected:
        raise SystemExit(f"Unexpected Spring AOT selection for {mode=} {task=}: {output}")
