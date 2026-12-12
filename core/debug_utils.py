"""Debug snapshot utilities with bounded retention and diagnostics."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

import cv2
import numpy as np


def save_debug_snapshot(
    image_bgr: np.ndarray,
    prefix: str,
    account_name: str = "",
    bot_state: str = "",
    metadata: dict | None = None,
    max_snapshots: int = 50,
) -> Path:
    """Save debug snapshot with metadata and enforce retention cap.

    Args:
        image_bgr: BGR image to save
        prefix: Filename prefix (e.g., "login_fail", "ocr_error")
        account_name: Account being processed
        bot_state: Bot state at capture time
        metadata: Additional diagnostic info (coords, OCR text, etc.)
        max_snapshots: Maximum snapshots to retain (oldest deleted)

    Returns:
        Path to saved snapshot
    """
    debug_dir = Path("debug_dumps")
    debug_dir.mkdir(exist_ok=True)

    # Generate filename
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    safe_account = "".join(c for c in account_name if c.isalnum() or c in "_-")[:20]
    filename = f"{prefix}_{safe_account}_{bot_state}_{timestamp}.png"
    output_path = debug_dir / filename

    # Save snapshot
    cv2.imwrite(str(output_path), image_bgr)

    # Save metadata as sidecar .txt
    if metadata:
        meta_path = output_path.with_suffix(".txt")
        lines = [
            f"Timestamp: {timestamp}",
            f"Account: {account_name}",
            f"Bot State: {bot_state}",
            f"Prefix: {prefix}",
            "",
            "Metadata:",
        ]
        for key, value in metadata.items():
            lines.append(f"  {key}: {value}")
        meta_path.write_text("\n".join(lines), encoding="utf-8")

    # Enforce retention cap
    _cleanup_old_snapshots(debug_dir, max_snapshots)

    return output_path


def _cleanup_old_snapshots(debug_dir: Path, max_snapshots: int):
    """Delete oldest snapshots beyond retention cap."""
    snapshots = sorted(debug_dir.glob("*.png"), key=lambda p: p.stat().st_mtime)
    if len(snapshots) > max_snapshots:
        to_delete = snapshots[: len(snapshots) - max_snapshots]
        for snapshot in to_delete:
            snapshot.unlink(missing_ok=True)
            # Also delete sidecar metadata
            snapshot.with_suffix(".txt").unlink(missing_ok=True)


def format_diagnostic_log(
    account_index: int,
    account_name: str,
    bot_state: str,
    step: str,
    attempt: int,
    elapsed_ms: float,
    current_size: tuple[int, int],
    ref_size: tuple[int, int],
    extra_info: dict | None = None,
) -> str:
    """Format structured diagnostic log entry.

    Returns:
        Formatted log string with all diagnostic context
    """
    cur_w, cur_h = current_size
    ref_w, ref_h = ref_size

    lines = [
        f"❌ DIAGNOSTIC:",
        f"  Account: #{account_index + 1} {account_name}",
        f"  State: {bot_state}",
        f"  Step: {step}",
        f"  Attempt: {attempt}",
        f"  Elapsed: {elapsed_ms:.1f}ms",
        f"  Window: ({cur_w}x{cur_h}) vs ref ({ref_w}x{ref_h})",
    ]

    if ref_w > 0 and ref_h > 0:
        scale_x = cur_w / ref_w
        scale_y = cur_h / ref_h
        if abs(scale_x - 1.0) > 0.1 or abs(scale_y - 1.0) > 0.1:
            lines.append(f"  ⚠️ Aspect ratio mismatch: scale_x={scale_x:.2f}, scale_y={scale_y:.2f}")

    if extra_info:
        lines.append("  Extra:")
        for key, value in extra_info.items():
            lines.append(f"    {key}: {value}")

    return "\n".join(lines)
