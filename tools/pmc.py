"""One-at-a-time PMC OAI-PMH retrieval, retaining the original envelope."""

import gzip
import io
import re
import time
import xml.etree.ElementTree as ET
import zlib
from datetime import datetime
from urllib.error import HTTPError
from urllib.request import Request, build_opener
from zoneinfo import ZoneInfo

from .acquire import NoRedirect
from .review_sources import MAX_BYTES, require

BASE = "https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/?verb=GetRecord&identifier="
PREFIX = "oai:pubmedcentral.nih.gov:"
NS = "{http://www.openarchives.org/OAI/2.0/}"


class Pause(Exception):
    """Stop external requests for this run."""


class Unavailable(Exception):
    """PMC does not supply a reusable record in this format."""


class OffPeak(Exception):
    """Complete a high-volume run outside PMC peak hours."""


def url(pmc):
    require(re.fullmatch("PMC[1-9][0-9]{0,10}", pmc))
    return BASE + PREFIX + pmc[3:] + "&metadataPrefix=pmc"


def unpack(data, encoding):
    require(0 < len(data) <= MAX_BYTES)
    if encoding == "gzip":
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
            data = stream.read(MAX_BYTES + 1)
    elif encoding == "deflate":
        stream = zlib.decompressobj()
        data = stream.decompress(data, MAX_BYTES + 1)
        require(stream.eof and not stream.unused_data)
    else:
        require(encoding in ("", "identity"))
    require(0 < len(data) <= MAX_BYTES)
    return data


def extract(data, pmc):
    require(len(data) <= MAX_BYTES and b"<!ENTITY" not in data and b"\x00" not in data)
    root = ET.fromstring(data)
    require(root.tag == NS + "OAI-PMH")
    error = root.find(NS + "error")
    if error is not None and error.get("code") in ("cannotDisseminateFormat", "idDoesNotExist"):
        raise Unavailable
    require(error is None)
    record, = root.findall(NS + "GetRecord/" + NS + "record")
    header, = record.findall(NS + "header")
    require(header.findtext(NS + "identifier") == PREFIX + pmc[3:])
    require(header.get("status") != "deleted")
    metadata, = record.findall(NS + "metadata")
    article, = list(metadata)
    require(article.tag.split("}")[-1] == "article")
    namespace = article.tag[:-len("article")]
    if namespace:
        for node in article.iter():
            if node.tag.startswith(namespace):
                node.tag = node.tag[len(namespace):]
    article.tail = None
    return ET.tostring(article, encoding="utf-8")


def peak():
    now = datetime.now(ZoneInfo("America/New_York"))
    return now.weekday() < 5 and 5 <= now.hour < 21


class Reader:
    def __init__(self):
        self.calls = 0
        self.opener = build_opener(NoRedirect)

    def __call__(self, pmc):
        if self.calls >= 100 and peak():
            raise OffPeak
        req = Request(url(pmc), headers={"Accept-Encoding": "gzip, deflate",
                                         "User-Agent": "ELARA-research/1.0"})
        time.sleep(1)
        self.calls += 1
        try:
            with self.opener.open(req, timeout=45) as reply:
                require(reply.status == 200)
                return unpack(reply.read(MAX_BYTES + 1),
                              reply.headers.get("Content-Encoding", "").casefold())
        except HTTPError as exc:
            if exc.code in (403, 429) or 500 <= exc.code < 600 or (exc.headers and exc.headers.get("Retry-After")):
                raise Pause(exc.code) from None
            raise
        except (EOFError, gzip.BadGzipFile, zlib.error):
            raise ValueError("Invalid compressed response") from None
