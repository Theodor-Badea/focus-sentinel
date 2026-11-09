from pathlib import Path

# Define used paths
CORE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = CORE_DIR.parent.parent
SHAME_GALLERY_PATH = PROJECT_ROOT / "data" / "shame_gallery"
TEST_GALLERY_PATH = SHAME_GALLERY_PATH / "test"

def initialize_directories():
    # ensures all necessary data and output directories exist
    # parents=True creates parent folders if missing
    # exist_ok=True prevents errors if the folder already exists

    SHAME_GALLERY_PATH.mkdir(parents=True, exist_ok=True)
    TEST_GALLERY_PATH.mkdir(parents=True, exist_ok=True)

    print("Project directories verified and ready.")
