"""Open a GCAM scenario dropped as plain XML or as a ZIP holding one XML file.

The file is streamed without unpacking it to disk. aphiam.gcam.activity reads it.
"""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, Iterator
import zipfile

MAX_XML_BYTES = 12 * 1024**3


class GcamXmlError(ValueError):
    """Raised when a GCAM scenario cannot be read."""


@contextmanager
def open_gcam_xml(path: Path) -> Iterator[tuple[BinaryIO, str, int]]:
    """Open a plain XML file or a ZIP containing exactly one XML member."""
    if not path.is_file():
        raise FileNotFoundError(path)
    suffixes = [suffix.lower() for suffix in path.suffixes]
    if suffixes and suffixes[-1] == ".xml":
        with path.open("rb") as stream:
            yield stream, path.name, path.stat().st_size
        return
    if not suffixes or suffixes[-1] != ".zip":
        raise GcamXmlError(f"{path} must be an XML file or a ZIP containing one XML file.")
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as error:
        raise GcamXmlError(f"{path} is not a readable ZIP archive.") from error
    with archive:
        members = [
            item
            for item in archive.infolist()
            if not item.is_dir() and item.filename.lower().endswith(".xml")
        ]
        if len(members) != 1:
            raise GcamXmlError(
                f"{path} must contain exactly one XML member; found {[item.filename for item in members]}."
            )
        member = members[0]
        if member.file_size > MAX_XML_BYTES:
            raise GcamXmlError(
                f"{member.filename} is {member.file_size} bytes, above the {MAX_XML_BYTES}-byte safety limit."
            )
        with archive.open(member) as stream:
            yield stream, member.filename, member.file_size
