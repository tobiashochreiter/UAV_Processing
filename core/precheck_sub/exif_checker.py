
import exiftool

def get_image_metadata(image_path:str) -> dict:
    """Liest EXIF/XMP-Tags eines einzelnen Bildes aus."""
    with exiftool.ExifToolHelper() as et:
        metadata = et.get_metadata(image_path)
        return metadata[0]




def scan_metadata(image_folder: str) -> dict:
    """Liest EXIF/XMP-Tags aller Bilder in einem Ordner aus."""
    print(f"[Precheck] Scanne Metadaten in: {image_folder}")
    # TODO: Integration von ExifTool oder exifread/pyexif
    return {"status": "success", "image_count": 0}