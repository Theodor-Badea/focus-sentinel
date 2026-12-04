from pathlib import Path

# Define used paths
CORE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = CORE_DIR.parent.parent
DATA_DIR = PROJECT_ROOT / "data"
SHAME_GALLERY_PATH = PROJECT_ROOT / "data" / "shame_gallery"
TEST_GALLERY_PATH = SHAME_GALLERY_PATH / "test"


def initialize_directories():
    # ensures all necessary data and output directories exist
    # parents=True creates parent folders if missing
    # exist_ok=True prevents errors if the folder already exists

    SHAME_GALLERY_PATH.mkdir(parents=True, exist_ok=True)
    TEST_GALLERY_PATH.mkdir(parents=True, exist_ok=True)

    print("Project directories verified and ready.")


def resolve_shame_path(stored_path: str | Path | None) -> Path | None:
    if not stored_path:
        return None

    raw = str(stored_path).strip()
    if not raw:
        return None

    candidate = Path(raw)
    if candidate.exists():
        return candidate

    filename = raw.replace("\\", "/").rsplit("/", 1)[-1]
    gallery_candidate = SHAME_GALLERY_PATH / filename
    if gallery_candidate.exists():
        return gallery_candidate

    if candidate.is_absolute():
        return candidate
    return SHAME_GALLERY_PATH / candidate


def get_next_image_index(directory, prefix):
    if not directory.exists():
        return 0

    max_index = -1

    for file_path in directory.glob(f"{prefix}*.png"):
        stem = file_path.stem  # remove extension
        num_str = stem.replace(prefix, "")
        try:
            index = int(num_str)
        except ValueError:
            continue

        max_index = max(max_index, index)

    return max_index + 1
