import os
from pymediainfo import MediaInfo
from typing import Dict
from PIL import Image
from PIL.ExifTags import TAGS
from pillow_heif import register_heif_opener
import piexif
from datetime import datetime, timedelta
import re

register_heif_opener()

class MediaType:
    def __init__(self, name: str, extensions: list[str], standard_extension: str, mimetype: str, has_exif: bool = False):
        self.name = name
        self.extensions = extensions
        self.standard_extension = standard_extension
        self.mimetype = mimetype
        self.has_exif = has_exif

    def __repr__(self):
        return (f"MediaType(name={self.name!r}, extensions={self.extensions!r}, "
                f"standard_extension={self.standard_extension!r}, mimetype={self.mimetype!r}, has_exif={self.has_exif!r})")

class MediaFile:

    fq_path: str
    media_type: MediaType
    timestamp: datetime | None
    raw_metadata: Dict[str, str]

    def __init__(self, fq_path: str, media_type: MediaType, timestamp: datetime=None, raw_metadata: Dict[str, str] = None):
        self.fq_path = fq_path
        self.media_type = media_type
        self.timestamp = timestamp
        self.raw_metadata = raw_metadata if raw_metadata is not None else {}

    def set_timestamp_from_raw_metadata(self):
        """
        Sets the timestamp of the MediaFile instance from its raw metadata.
        """

        # Default
        self.timestamp = None

        # No metadata
        if not self.raw_metadata:
            return
        
        # EXIF
        if 'DateTimeOriginal' in self.raw_metadata:
            self.timestamp = get_exif_datetime(self.raw_metadata['DateTimeOriginal'])

        if 'SubsecTimeOriginal' in self.raw_metadata and self.raw_metadata['SubsecTimeOriginal'] is not None:
            subsec = self.raw_metadata['SubsecTimeOriginal']
            try:
                subsec_int = int(subsec)
                # Scale to microseconds based on digit count
                if len(subsec) == 1:
                    micro = subsec_int * 100_000  # tenths
                elif len(subsec) == 2:
                    micro = subsec_int * 10_000   # hundredths
                elif len(subsec) == 3:
                    micro = subsec_int * 1_000    # thousandths
                else:
                    # If more than 3 digits, treat as microseconds directly (rare)
                    micro = subsec_int
                self.timestamp = self.timestamp.replace(microsecond=micro)
            except Exception:
                pass

        # Apple QuickTime from iPhone
        elif 'comapplequicktimecreationdate' in self.raw_metadata:
            self.timestamp = get_apple_quicktime_creation_date(self.raw_metadata['comapplequicktimecreationdate'])

        # MP4 from iPhone
        elif 'recorded_date' in self.raw_metadata:
            self.timestamp = get_apple_quicktime_creation_date(self.raw_metadata['recorded_date'])

        # Older AVI format "mastered_date"
        elif 'mastered_date' in self.raw_metadata:
            self.timestamp = get_avi_mastered_date(self.raw_metadata['mastered_date'])

        # Older format "encoded_date"
        elif 'encoded_date' in self.raw_metadata:
            self.timestamp = get_encoded_date_creation_date(self.raw_metadata['encoded_date'])

        # Biography legacy filename format: "2018-03-30--10-33-00---e49cf080bf9c11265608178f1addd0804414f8e4"
        elif get_biography_creation_date(os.path.basename(self.fq_path)):
            print("Found legacy biography creation date in filename")
            self.timestamp = get_biography_creation_date(os.path.basename(self.fq_path))

        elif 'file_last_modification_date__local' in self.raw_metadata:
            self.timestamp = get_file_last_modification_date__local(self.raw_metadata['file_last_modification_date__local'])




    def __repr__(self):
        return f"MediaFile(fq_path={self.fq_path!r}, timestamp={self.timestamp!r}, media_type={self.media_type!r})"

MEDIA_TYPES = [
    MediaType(name="JPEG Image", extensions=["jpg", "jpeg"], standard_extension="jpeg", mimetype="image/jpeg", has_exif=True),
    MediaType(name="HEIC Image", extensions=["heic"], standard_extension="heic", mimetype="image/heic", has_exif=True),
    MediaType(name="MP4 Video", extensions=["mp4"], standard_extension="mp4", mimetype="video/mp4", has_exif=False),
    MediaType(name="Quicktime Video", extensions=["mov", "qt"], standard_extension="mov", mimetype="video/quicktime", has_exif=False),
    MediaType(name="AVI Video", extensions=["avi"], standard_extension="avi", mimetype="video/x-msvideo", has_exif=False),
    MediaType(name="MPEG Video", extensions=["mpg", "mpeg"], standard_extension="mpg", mimetype="video/mpeg", has_exif=False),
]

def get_media_type(filename: str) -> MediaType | None:
    """
    Returns the MediaType for a given file extension, or None if not found.
    """
    file_extension = os.path.splitext(filename)[1][1:].lower()
    for media_type in MEDIA_TYPES:
        if file_extension in media_type.extensions:
            return media_type
    return None

def create_media_file(fq_path: str) -> MediaFile | None:
    """
    Creates a MediaFile instance for the given file path.
    """

    # Determine the media type based on the file extension.
    # If the media type is not recognized, return None straight away.    
    media_type = get_media_type(fq_path)
    if media_type is None:
        return None
    media_file = MediaFile(fq_path=fq_path, media_type=media_type, raw_metadata=None)

    # Try to extract metadata using the appropriate method.
    # There are files which have no EXIF data, but still have metadata that can be extracted using PyMediaInfo.
    if media_type.has_exif:
        media_file.raw_metadata = raw_media_info_exif(media_file)
    else:
        media_file.raw_metadata = raw_media_info_pymediainfo(media_file)

    # Set the timestamp from the raw metadata
    media_file.set_timestamp_from_raw_metadata()

    # Set the camera model from the raw metadata
    make = media_file.raw_metadata.get('Make', media_file.raw_metadata.get('make', media_file.raw_metadata.get('comapplequicktimemake', '')))
    model = media_file.raw_metadata.get('Model', media_file.raw_metadata.get('model', media_file.raw_metadata.get('comapplequicktimemodel', '')))
    media_file.camera = f"{make} {model}".strip()

    # If there is a timestamp, we set a suggested filename
    if media_file.timestamp:
        media_file.suggested_filename = f"{media_file.timestamp.strftime('%Y-%m-%d_%H-%M-%S')}-{int(media_file.timestamp.microsecond / 1000):03d}.{media_file.media_type.standard_extension}"
    else:
        media_file.suggested_filename = "-"

    return media_file

def get_biography_creation_date(filename: str) -> datetime | None:
    """
    Parses a datetime from a legacy Biography filename like '2018-03-30--10-33-00---e49cf080bf9c11265608178f1addd0804414f8e4'
    and returns a datetime object.
    """
    match = re.match(r"(\d{4}-\d{2}-\d{2})--(\d{2}-\d{2}-\d{2})", filename)
    if not match:
        return None
    date_part, time_part = match.groups()
    try:
        return datetime.strptime(f"{date_part} {time_part}", "%Y-%m-%d %H-%M-%S")
    except ValueError:
        return None

def get_exif_datetime(date_str: str) -> datetime | None:
    """
    Reads the EXIF datetime string and returns a datetime object.
    If the string is not in the expected format, returns None.
    """
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str[:19], "%Y:%m:%d %H:%M:%S")
    except ValueError:
        try:
            print(f"Error parsing EXIF date: :{repr(date_str)}:")
            return datetime.strptime(date_str[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            print(f"Error parsing EXIF date: :{repr(date_str)}:")
            return None

def get_apple_quicktime_creation_date(date_str: str) -> datetime | None:
    """
    Reads the Apple QuickTime creation date string and returns a datetime object.
    If the string is not in the expected format, returns None.
    """
    try:
        return datetime.strptime(date_str, "%Y-%m-%dT%H:%M:%S%z").replace(tzinfo=None)
    except ValueError:
        return None

def get_encoded_date_creation_date(date_str: str) -> datetime | None:
    """
    Reads something like '2018-03-30 10:50:58 UTC' and returns a datetime object.
    """
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S %Z")
        dt = dt + timedelta(hours=2)
        return dt.replace(tzinfo=None)
    except ValueError:
        return None

def get_avi_mastered_date(date_str: str) -> datetime | None:
    """
    Reads the AVI mastered date string and returns a datetime object.
    If the string is not in the expected format, returns None.
    """

    # Insert leading zero for single-digit month after the first slash
    try:
        return datetime.strptime(date_str, "%Y/%m/%d %I:%M%p")
    except Exception:
        return None

def get_file_last_modification_date__local(date_str: str) -> datetime | None:
    """
    Reads the 'file_last_modification_date__local' date string and returns a datetime object.
    """
    try:
        return datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None

def raw_media_info_pymediainfo(media_file: MediaFile):
    """
        Gets the raw media information for a given MediaFile instance using PyMediaInfo.
    """

    media_info = MediaInfo.parse(media_file.fq_path)
    for track in media_info.tracks:
        if track.track_type == "General":
            return {key: value for key, value in track.__dict__.items()}
    return {}

def raw_media_info_exif(media_file: MediaFile):
    """
        Gets the raw EXIF media information for a given MediaFile instance which supports EXIF.
    """

    try:
        image = Image.open(media_file.fq_path)

        # JPEG / standard EXIF
        if hasattr(image, '_getexif') and image._getexif() is not None:
            return {TAGS.get(tag_id, tag_id): value.decode('latin-1') if isinstance(value, bytes) else value for tag_id, value in image._getexif().items()}

        # HEIF/HEIC EXIF
        elif 'exif' in image.info:
            exif_dict = piexif.load(image.info['exif'])
            data = {}
            for ifd in exif_dict.values():
                if ifd:
                    data.update({TAGS.get(tag_id, tag_id): value.decode('latin-1') if isinstance(value, bytes) else value for tag_id, value in ifd.items()})
            return data

        return {}

    except Exception as e:
        print(f"Error reading EXIF data: {e}")
        return {}
