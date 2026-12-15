
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WORKER_DIR = PROJECT_ROOT / "backend" / "quiz_worker"
PACKAGE_DIR = WORKER_DIR / "package"

ZIP_PATH = PROJECT_ROOT / "backend" / "quiz_worker.zip"

if not PACKAGE_DIR.exists():
    raise FileNotFoundError("Dependency package folder not found.")

if not (WORKER_DIR / "lambda_function.py").exists():
    raise FileNotFoundError("lambda_function.py not found.")

print("Creating Quiz Worker deployment ZIP...")

with zipfile.ZipFile(
    ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED
) as zip_file:

    # Add worker Lambda code at ZIP root
    zip_file.write(
        WORKER_DIR / "lambda_function.py",
        "lambda_function.py"
    )

    # Add dependencies at ZIP root
    for file_path in PACKAGE_DIR.rglob("*"):
        if file_path.is_file():
            archive_name = file_path.relative_to(PACKAGE_DIR)
            zip_file.write(file_path, archive_name)

size_mb = ZIP_PATH.stat().st_size / (1024 * 1024)

print("\nPACKAGE CREATED SUCCESSFULLY")
print("ZIP:", ZIP_PATH)
print(f"Compressed size: {size_mb:.2f} MB")
