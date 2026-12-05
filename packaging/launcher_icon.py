"""Apply our ICO to the icon resources already reserved in the verified distlib w64 launcher.

Keeping the PE sections and their lengths intact also preserves the appended Python
entry point. Used only by the cross-platform Windows package builder.
"""
from struct import pack, pack_into, unpack_from


def with_icon(launcher: bytes, icon: bytes) -> bytes:
    data = bytearray(launcher)
    pe = unpack_from("<I", data, 60)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        raise ValueError("Unknown launcher format")
    section_count = unpack_from("<H", data, pe + 6)[0]
    sections = pe + 24 + unpack_from("<H", data, pe + 20)[0]
    for i in range(section_count):
        section = sections + i * 40
        if data[section:section + 8].rstrip(b"\0") == b".rsrc":
            _, rva, length, base = unpack_from("<4I", data, section + 8)
            break
    else:
        raise ValueError("Launcher has no Windows resources")

    def entries(directory):
        named, numbered = unpack_from("<HH", data, base + directory + 12)
        for i in range(named + numbered):
            yield unpack_from("<II", data, base + directory + 16 + 8 * i)

    def resources(kind):
        items = {}
        for key, first in entries(0):
            if key != kind:
                continue
            for ident, second in entries(first & 0x7fffffff):
                for _, entry in entries(second & 0x7fffffff):
                    if entry & 0x80000000 or ident in items:
                        raise ValueError("Unexpected icon resource directory")
                    addr, size = unpack_from("<II", data, base + entry)
                    start = base + addr - rva
                    if start < base or start + size > base + length:
                        raise ValueError("Icon exceeds Windows resource section")
                    items[ident] = start, size, base + entry
        return items

    def replace(resource, blob):
        start, capacity, entry = resource
        if len(blob) > capacity:
            raise ValueError("Application icon exceeds the launcher's reserved icon space")
        data[start:start + capacity] = blob.ljust(capacity, b"\0")
        pack_into("<I", data, entry + 4, len(blob))

    reserved, kind, count = unpack_from("<3H", icon)
    slots = sorted(resources(3).items(), key=lambda item: item[1][1])
    groups = resources(14)
    if (reserved, kind, count) != (0, 1, len(slots)) or len(groups) != 1:
        raise ValueError("Icon and launcher image counts differ")
    group = bytearray(icon[:6])
    for i, (ident, slot) in enumerate(slots):
        header = 6 + 16 * i
        size, offset = unpack_from("<II", icon, header + 8)
        image = icon[offset:offset + size]
        if len(image) != size or not image.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Expected an embedded PNG icon")
        replace(slot, image)
        group.extend(icon[header:header + 12] + pack("<H", ident))
    replace(next(iter(groups.values())), group)
    return bytes(data)
