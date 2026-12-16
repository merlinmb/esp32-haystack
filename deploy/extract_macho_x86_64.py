#!/usr/bin/env python3
"""Extract the x86_64 thin slice from a universal Mach-O file.

The CoreADI library in iTunes 12.8.3 is a universal binary containing i386 and
x86_64 slices. The os-findmy-e emulator requires the thin x86_64 slice.

Usage:
    python3 deploy/extract_macho_x86_64.py <CoreADI> <CoreADI.x86_64>
"""

import os
import struct
import sys

CPU_TYPE_X86_64 = 0x01000007
MH_MAGIC_64 = 0xFEEDFACF
FAT_MAGIC = 0xCAFEBABE
FAT_MAGIC_64 = 0xCAFEBABF


def fail(message):
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def main():
    if len(sys.argv) != 3:
        fail("usage: extract_macho_x86_64.py <source> <destination>")
    source, destination = sys.argv[1], sys.argv[2]
    with open(source, "rb") as stream:
        data = stream.read()

    if len(data) < 8:
        fail("file is too small")

    magic_be = struct.unpack_from(">I", data, 0)[0]
    magic_le = struct.unpack_from("<I", data, 0)[0]

    if magic_be in (FAT_MAGIC, FAT_MAGIC_64):
        nfat = struct.unpack_from(">I", data, 4)[0]
        entry_size = 20 if magic_be == FAT_MAGIC else 32
        entries = []
        for index in range(nfat):
            base = 8 + index * entry_size
            if magic_be == FAT_MAGIC:
                cputype, cpusubtype, offset, size, _align = struct.unpack_from(
                    ">IIIII", data, base
                )
            else:
                cputype, cpusubtype, offset, size, _align, _reserved = (
                    struct.unpack_from(">IIQQII", data, base)
                )
            entries.append((cputype, cpusubtype, offset, size))
        target = next((entry for entry in entries if entry[0] == CPU_TYPE_X86_64), None)
        if target is None:
            fail("no x86_64 slice found")
        _cpu, _sub, offset, size = target
        if offset + size > len(data):
            fail("x86_64 slice extends beyond file")
        thin = data[offset:offset + size]
        print(
            "fat slices:",
            ", ".join(f"cpu={entry[0]:#x} size={entry[3]}" for entry in entries),
        )
        print(f"extracting x86_64 slice offset={offset} size={size}")
    elif magic_le == MH_MAGIC_64:
        cputype = struct.unpack_from("<I", data, 4)[0]
        if cputype != CPU_TYPE_X86_64:
            fail(f"thin Mach-O is not x86_64 (cpu={cputype:#x})")
        thin = data
        print("input is already a thin x86_64 Mach-O")
    else:
        fail(f"unexpected magic: big={magic_be:#x} little={magic_le:#x}")

    if len(thin) < 32 or struct.unpack_from("<I", thin, 0)[0] != MH_MAGIC_64:
        fail("extracted slice is not a 64-bit Mach-O")
    if struct.unpack_from("<I", thin, 4)[0] != CPU_TYPE_X86_64:
        fail("extracted slice is not x86_64")

    directory = os.path.dirname(os.path.abspath(destination))
    temporary = os.path.join(directory, os.path.basename(destination) + ".tmp")
    with open(temporary, "wb") as stream:
        stream.write(thin)
    os.chmod(temporary, 0o600)
    os.replace(temporary, destination)
    print(f"wrote {destination} ({len(thin)} bytes)")


if __name__ == "__main__":
    main()
