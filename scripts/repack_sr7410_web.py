#!/usr/bin/env python3
"""Unpack, verify, overlay, and repack OYang66/zte-sr7410-openwrt Web images.

Matches the SR74WEB1 container & B-header CRC32 format used by
OYang66/zte-sr7410-openwrt/scripts/package_stable_firmware.py, strictly
enforcing the 0x3540000 (53.25 MiB) B-root size ceiling so repacked images
never overflow B-slot NAND.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import zlib

WEB_MAGIC_0 = 0x34375253  # "SR74"
WEB_MAGIC_1 = 0x31424557  # "WEB1"
HEADER_LEN = 0x20000      # 128 KiB
ROOT_ALIGN = 0x20000      # 128 KiB
ROOT_MAX_SAFE = 0x3540000 # 53.25 MiB (6B3 ceiling; enforced for both profiles)

PROFILES = {
    "6B3": {
        "prefix_crc32": 0xC605F32E,
        "kernel_len": 0x520000,   # 5,373,952 B
        "root_max": 0x3540000,    # 55,836,672 B
    },
    "7B4": {
        "prefix_crc32": 0xA8C44231,
        "kernel_len": 0x560000,   # 5,636,096 B
        "root_max": 0x3540000,    # Safe shared cap matching upstream package_stable_firmware.py
    },
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_web_image(path: Path, expected_profile: str | None = None) -> dict:
    data = path.read_bytes()
    if len(data) < 80:
        raise ValueError(f"{path}: file too small ({len(data)} bytes)")
    fields = struct.unpack_from("<12I", data, 0)
    magic0, magic1, profile_crc, total_size = fields[0:4]
    k_off, k_len, r_off, r_len, h_off, h_len, flags, reserved = fields[4:12]
    if (magic0, magic1) != (WEB_MAGIC_0, WEB_MAGIC_1):
        raise ValueError(f"{path}: bad magic {(hex(magic0), hex(magic1))}")
    if total_size != len(data):
        raise ValueError(f"{path}: total_size mismatch ({total_size} != {len(data)})")
    if (k_off, r_off, h_off, h_len) != (80, 80 + k_len, 80 + k_len + r_len, HEADER_LEN):
        raise ValueError(f"{path}: unexpected segment layout {fields[4:10]}")
    if h_off + h_len != len(data):
        raise ValueError(f"{path}: segments do not span entire file")
    expected_sha = data[48:80]
    actual_sha = hashlib.sha256(data[80:]).digest()
    if expected_sha != actual_sha:
        raise ValueError(f"{path}: payload SHA-256 mismatch")

    profile_name = None
    for name, info in PROFILES.items():
        if profile_crc == info["prefix_crc32"]:
            profile_name = name
            break
    if profile_name is None:
        raise ValueError(f"{path}: unknown profile CRC32 {hex(profile_crc)}")
    if expected_profile and profile_name != expected_profile:
        raise ValueError(f"{path}: expected profile {expected_profile}, got {profile_name}")

    profile = PROFILES[profile_name]
    if k_len != profile["kernel_len"]:
        raise ValueError(f"{path}: unexpected kernel length {k_len} (expected {profile['kernel_len']})")
    if r_len % ROOT_ALIGN != 0 or r_len > profile["root_max"]:
        raise ValueError(f"{path}: invalid root length {r_len} (max {profile['root_max']})")

    kernel = data[k_off:k_off + k_len]
    root = data[r_off:r_off + r_len]
    b_header = data[h_off:h_off + h_len]
    verify_b_header(b_header, root, profile["root_max"])
    return {
        "profile": profile_name,
        "profile_crc32": profile_crc,
        "flags": flags,
        "reserved": reserved,
        "kernel": kernel,
        "root": root,
        "b_header": b_header,
        "headroom_bytes": profile["root_max"] - r_len,
    }


def compute_rootfs_crc32(root_data: bytes, root_max: int) -> int:
    crc = zlib.crc32(root_data)
    for offset in range(len(root_data), root_max, ROOT_ALIGN):
        crc = zlib.crc32(b"\xff" * min(ROOT_ALIGN, root_max - offset), crc)
    return crc & 0xFFFFFFFF


def verify_b_header(b_header: bytes, root_data: bytes, root_max: int) -> dict:
    if len(b_header) != HEADER_LEN:
        raise ValueError(f"B-header length must be {HEADER_LEN}, got {len(b_header)}")
    inner_exp = struct.unpack_from("<I", b_header, 0xA4)[0]
    inner_got = zlib.crc32(b_header[:0xA4]) & 0xFFFFFFFF
    if inner_exp != inner_got:
        raise ValueError(f"B-header inner CRC32 mismatch: {hex(inner_got)} != {hex(inner_exp)}")
    outer_exp = struct.unpack_from("<I", b_header, 0x1FC)[0]
    outer_got = zlib.crc32(b_header[:0x1FC]) & 0xFFFFFFFF
    if outer_exp != outer_got:
        raise ValueError(f"B-header outer CRC32 mismatch: {hex(outer_got)} != {hex(outer_exp)}")
    root_exp = struct.unpack_from("<I", b_header, 0x48)[0]
    root_got = compute_rootfs_crc32(root_data, root_max)
    if root_exp != root_got:
        raise ValueError(f"B-header rootfs CRC32 mismatch: {hex(root_got)} != {hex(root_exp)}")
    serial = struct.unpack_from("<I", b_header, 0x1F4)[0]
    return {"serial": serial, "rootfs_crc32": f"{root_got:08x}"}


def build_web_image(kernel: bytes, root_data: bytes, b_header_in: bytes, profile_name: str,
                    flags: int = 1, bump_serial: bool = True) -> tuple[bytes, dict]:
    profile = PROFILES[profile_name]
    if len(kernel) != profile["kernel_len"]:
        raise ValueError(f"Kernel length mismatch for {profile_name}")
    if len(root_data) % ROOT_ALIGN != 0:
        raise ValueError("RootFS must be 128 KiB aligned")
    if len(root_data) > profile["root_max"]:
        raise ValueError(
            f"RootFS size {len(root_data)} exceeds B-root limit {profile['root_max']} "
            f"(overflow by {len(root_data) - profile['root_max']} bytes)"
        )
    header = bytearray(b_header_in)
    new_root_crc = compute_rootfs_crc32(root_data, profile["root_max"])
    struct.pack_into("<I", header, 0x48, new_root_crc)
    struct.pack_into("<I", header, 0xA4, zlib.crc32(header[:0xA4]) & 0xFFFFFFFF)
    old_serial = struct.unpack_from("<I", header, 0x1F4)[0]
    new_serial = old_serial + 1 if bump_serial else old_serial
    struct.pack_into("<I", header, 0x1F4, new_serial)
    struct.pack_into("<I", header, 0x1FC, zlib.crc32(header[:0x1FC]) & 0xFFFFFFFF)

    verify_b_header(bytes(header), root_data, profile["root_max"])
    payload = kernel + root_data + bytes(header)
    web_hdr = struct.pack(
        "<12I",
        WEB_MAGIC_0,
        WEB_MAGIC_1,
        profile["prefix_crc32"],
        80 + len(payload),
        80,
        len(kernel),
        80 + len(kernel),
        len(root_data),
        80 + len(kernel) + len(root_data),
        len(header),
        flags,
        0,
    ) + hashlib.sha256(payload).digest()
    image = web_hdr + payload
    meta = {
        "profile": profile_name,
        "total_size": len(image),
        "sha256": sha256_bytes(image),
        "root_size": len(root_data),
        "root_max": profile["root_max"],
        "headroom_bytes": profile["root_max"] - len(root_data),
        "header_serial": new_serial,
        "rootfs_crc32": f"{new_root_crc:08x}",
    }
    return image, meta


def copy_overlay(overlay_dir: Path, root_dir: Path) -> int:
    count = 0
    for src in sorted(overlay_dir.rglob("*")):
        rel = src.relative_to(overlay_dir)
        dst = root_dir / rel
        if src.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
        elif src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            if rel.parts[:2] in (("etc", "init.d"), ("etc", "uci-defaults")) or rel.parts[:1] in (("bin",), ("sbin",)):
                dst.chmod(0o755)
            count += 1
    return count


def cmd_verify(args: argparse.Namespace) -> None:
    parsed = parse_web_image(args.image, args.profile)
    hdr_info = verify_b_header(parsed["b_header"], parsed["root"], PROFILES[parsed["profile"]]["root_max"])
    print(json.dumps({
        "ok": True,
        "image": str(args.image),
        "profile": parsed["profile"],
        "kernel_len": len(parsed["kernel"]),
        "root_len": len(parsed["root"]),
        "root_max": PROFILES[parsed["profile"]]["root_max"],
        "headroom_bytes": parsed["headroom_bytes"],
        "header_serial": hdr_info["serial"],
        "rootfs_crc32": hdr_info["rootfs_crc32"],
        "sha256": sha256_bytes(args.image.read_bytes()),
    }, indent=2))


def cmd_repack(args: argparse.Namespace) -> None:
    parsed = parse_web_image(args.input, args.profile)
    profile_name = parsed["profile"]
    root_max = PROFILES[profile_name]["root_max"]

    work = args.work_dir.resolve()
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True, mode=0o700)
    raw_root = work / "base-root.squashfs"
    raw_root.write_bytes(parsed["root"])
    rootfs_dir = work / "rootfs"

    subprocess.run(["unsquashfs", "-d", str(rootfs_dir), str(raw_root)], check=True)

    # Save detected target arch (e.g. aarch64_cortex-a53) for GitHub Actions output
    arch_file = rootfs_dir / "etc" / "apk" / "arch"
    detected_arch = arch_file.read_text(encoding="utf-8").strip() if arch_file.is_file() else "unknown"
    print(f"Detected rootfs APK arch: {detected_arch}")

    copied = 0
    if args.overlay_dir and args.overlay_dir.is_dir():
        copied += copy_overlay(args.overlay_dir, rootfs_dir)

    if args.inject_apk_dir and args.inject_apk_dir.is_dir():
        target_dir = rootfs_dir / "etc" / "sr7410-custom-apks"
        target_dir.mkdir(parents=True, exist_ok=True)
        for apk in sorted(args.inject_apk_dir.glob("*.apk")):
            shutil.copy2(apk, target_dir / apk.name)
            copied += 1

    new_squashfs = work / "new-root.squashfs"
    subprocess.run([
        "mksquashfs", str(rootfs_dir), str(new_squashfs),
        "-noappend", "-all-root", "-comp", "xz", "-b", "524288",
        "-Xdict-size", "100%", "-mkfs-time", "0", "-all-time", "0",
        "-no-xattrs", "-nopad",
    ], check=True)
    sq_data = new_squashfs.read_bytes()
    if sq_data[:4] != b"hsqs":
        raise ValueError("Generated file is not a valid SquashFS image")
    pad_len = (-len(sq_data)) % ROOT_ALIGN
    padded_root = sq_data + (b"\xff" * pad_len)

    if len(padded_root) > root_max:
        raise ValueError(
            f"Repacked RootFS ({len(padded_root)} B) exceeds B-root safe limit ({root_max} B) "
            f"by {len(padded_root) - root_max} B. Move large plugins to Extroot bundle!"
        )

    out_bytes, meta = build_web_image(
        parsed["kernel"], padded_root, parsed["b_header"],
        profile_name, flags=parsed["flags"], bump_serial=True,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(out_bytes)

    # Re-verify written output from disk
    check = parse_web_image(args.output, profile_name)
    meta.update({
        "ok": True,
        "output": str(args.output),
        "squashfs_size": len(sq_data),
        "overlay_files_added": copied,
        "detected_apk_arch": detected_arch,
        "reverified_headroom_bytes": check["headroom_bytes"],
    })
    print(json.dumps(meta, indent=2))
    if args.manifest:
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        args.manifest.write_text(json.dumps(meta, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify or repack SR7410 Web U-Boot firmware images")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_verify = sub.add_parser("verify", help="Verify an SR7410-WEB-*.bin image")
    p_verify.add_argument("image", type=Path)
    p_verify.add_argument("--profile", choices=("6B3", "7B4"))
    p_verify.set_defaults(func=cmd_verify)

    p_repack = sub.add_parser("repack", help="Unpack, inject overlay, and repack an SR7410-WEB-*.bin image")
    p_repack.add_argument("--input", type=Path, required=True)
    p_repack.add_argument("--output", type=Path, required=True)
    p_repack.add_argument("--work-dir", type=Path, required=True)
    p_repack.add_argument("--profile", choices=("6B3", "7B4"))
    p_repack.add_argument("--overlay-dir", type=Path)
    p_repack.add_argument("--inject-apk-dir", type=Path)
    p_repack.add_argument("--manifest", type=Path)
    p_repack.set_defaults(func=cmd_repack)

    args = parser.parse_args()
    try:
        args.func(args)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
