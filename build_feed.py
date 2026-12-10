"""Generate the Autorus Yandex Direct feed from the catalog export."""

import argparse
from collections import Counter
from datetime import datetime
import gzip
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

CATEGORY_ROOTS = {
    "tires": {"105", "106"},
    "oils": {"369", "374", "375", "389", "390"},
    "batteries": {"115", "116", "117", "733", "1250"},
}
MAX_BYTES = 512_000_000


def select_categories(categories):
    by_id = {category.attrib["id"]: category for category in categories}
    roots = {category_id: kind for kind, ids in CATEGORY_ROOTS.items() for category_id in ids}
    missing = roots.keys() - by_id.keys()
    if missing:
        raise ValueError(f"Catalog category IDs changed: {sorted(missing)}")

    selected = {}
    required = set()
    for category_id in by_id:
        path = [category_id]
        parent = by_id[category_id].get("parentId")
        while parent:
            if parent in path:
                raise ValueError(f"Category cycle for {category_id}")
            path.append(parent)
            parent = by_id[parent].get("parentId")
        for ancestor in path:
            if ancestor in roots:
                selected[category_id] = roots[ancestor]
                required.update(path)
                break
    return selected, [category for category in categories if category.get("id") in required]


def build(source, target):
    counts = Counter()
    seen = set()
    stack = []
    selected = {}
    header = {}
    xml_bytes = 0

    def write(data):
        nonlocal xml_bytes
        xml_bytes += len(data)
        if xml_bytes > MAX_BYTES:
            raise ValueError("Uncompressed YML exceeds 512 MB")
        target.write(data)

    def write_element(element):
        element.tail = None
        write(ET.tostring(element, encoding="utf-8") + b"\n")

    for event, element in ET.iterparse(source, events=("start", "end")):
        if event == "start":
            stack.append(element)
            if len(stack) == 1 and element.tag != "yml_catalog":
                raise ValueError("Expected yml_catalog root")
            if len(stack) == 3 and element.tag == "offers":
                if not selected or not {"name", "company", "url"} <= header.keys():
                    raise ValueError("Missing catalog header or target categories")
                source_date = datetime.fromisoformat(stack[0].attrib["date"])
                if source_date.tzinfo:
                    source_date = source_date.astimezone(ZoneInfo("Europe/Moscow"))
                write(b'<?xml version="1.0" encoding="UTF-8"?>\n')
                write(f'<yml_catalog date="{source_date:%Y-%m-%d %H:%M}">\n<shop>\n'.encode())
                for field in ("name", "company", "url", "categories"):
                    write_element(header[field])
                    if field == "url":
                        write(b'<currencies><currency id="RUB" rate="1"/></currencies>\n')
                write(b"<offers>\n")
            continue

        if len(stack) == 3:
            if element.tag in {"name", "company", "url"}:
                header[element.tag] = element
            elif element.tag == "categories":
                selected, categories = select_categories(element.findall("category"))
                header["categories"] = ET.Element("categories")
                header["categories"].extend(categories)
            stack[-2].remove(element)

        if len(stack) == 4 and stack[-2].tag == "offers":
            if element.tag == "offer":
                kind = selected.get(element.findtext("categoryId"))
                if kind:
                    offer_id = element.attrib["id"]
                    if offer_id in seen:
                        raise ValueError(f"Duplicate selected offer ID: {offer_id}")
                    seen.add(offer_id)
                    for child in list(element):
                        if child.tag.lower() == "currencyid":
                            element.remove(child)
                    price = element.find("price")
                    position = list(element).index(price) + 1 if price is not None else len(element)
                    currency = ET.Element("currencyId")
                    currency.text = "RUB"
                    element.insert(position, currency)
                    write_element(element)
                    counts[kind] += 1
                    if element.get("available") == "true":
                        counts["available"] += 1
            stack[-2].remove(element)
        stack.pop()

    if any(not counts[kind] for kind in CATEGORY_ROOTS):
        raise ValueError(f"At least one category group is empty: {dict(counts)}")
    write(b"</offers>\n</shop>\n</yml_catalog>\n")
    return counts, xml_bytes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        archive = Path(temp) / args.output.name
        with gzip.open(archive, "wb", compresslevel=5) as target:
            counts, xml_bytes = build(args.source, target)
        gzip_bytes = archive.stat().st_size
        if gzip_bytes > MAX_BYTES:
            raise ValueError("Compressed YML exceeds 512 MB")
        archive.replace(args.output)
    print(f"Offers: {dict(counts)}. XML: {xml_bytes:,} bytes. GZIP: {gzip_bytes:,} bytes.")


if __name__ == "__main__":
    main()
