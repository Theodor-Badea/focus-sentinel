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

def delete_image():
    return
    # TODO - delete an image (using it's path / number, first decide which is best)
