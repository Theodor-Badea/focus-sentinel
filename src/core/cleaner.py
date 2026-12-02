import os

from core.structure import TEST_GALLERY_PATH


def clear_test_gallery():
    if not TEST_GALLERY_PATH.exists():
        print("Directory does not exist, nothing to clean")
        return

    deleted_count = 0

    # go through each file
    for file_path in TEST_GALLERY_PATH.glob("*"):
        if file_path.is_file():
            file_path.unlink()
            deleted_count += 1

    print(f"Cleaned {deleted_count} files from test directory")


def delete_image(image_path):
    # Make sure the path is not empty
    if image_path is None or image_path == "":
        return False

    # Check if the file exists on disk
    if not os.path.exists(image_path):
        return False

    # Check if the path is a real file and not a folder
    if not os.path.isfile(image_path):
        return False

    try:
        os.remove(image_path)
        return True
    except OSError:
        print(f"Could not delete file: {image_path}")
        return False


def delete_images(image_paths):
    deleted_count = 0

    # Delete each image one by one
    for image_path in image_paths:
        was_deleted = delete_image(image_path)
        if was_deleted:
            deleted_count = deleted_count + 1

    return deleted_count
