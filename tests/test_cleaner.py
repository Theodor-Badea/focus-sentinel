import os

from core.cleaner import delete_image, delete_images


def test_delete_existing_image():
    test_file = "test_temp_image.jpg"

    # Create a temporary file for testing
    with open(test_file, "w") as file:
        file.write("dummy image data")

    assert os.path.exists(test_file) is True

    # Delete file
    result = delete_image(test_file)

    assert result is True
    assert os.path.exists(test_file) is False

    print("test_delete_existing_image passed")


def test_delete_invalid_paths():
    # Check that missing or empty paths return False without crashing
    assert delete_image("file_that_does_not_exist.jpg") is False
    assert delete_image("") is False
    assert delete_image(None) is False

    print("test_delete_invalid_paths passed!")


def test_delete_multiple_images():
    file_1 = "test_cam.jpg"
    file_2 = "test_desk.jpg"

    # Create two temporary files
    with open(file_1, "w") as f1:
        f1.write("cam")

    with open(file_2, "w") as f2:
        f2.write("desk")

    # Pass 2 real files and 1 missing file

    files_to_delete = [file_1, file_2, "missing_image.jpg"]
    deleted_count = delete_images(files_to_delete)

    assert deleted_count == 2
    assert os.path.exists(file_1) is False
    assert os.path.exists(file_2) is False

    print("test_delete_multiple_images passed!")


if __name__ == "__main__":
    test_delete_existing_image()
    test_delete_invalid_paths()
    test_delete_multiple_images()
    print("All cleaner tests passed successfully!")
