# PSS Auto Blend & Resource Manager - Flet UI Migration

## Installation

Install Flet and dependencies:

```powershell
pip install flet
```

All other dependencies (OpenCV, mss, rapidocr, keyboard, pywin32) remain the same.

## Running the Flet App

```powershell
python main_flet.py
```

The original PySide6 version remains available:

```powershell
python main.py
```

## Architecture

### Core Modules (Unchanged)
- `config_manager.py` - JSON persistence
- `core/win_input.py` - Win32 input automation
- `core/vision.py` - Screen capture, OCR, template matching
- `core/bot_engine.py` - Original PySide6 bot engine (Qt Signals)

### New Flet Components
- `core/bot_engine_flet.py` - Callback-based bot engine for Flet
- `main_flet.py` - Flet app entry point with dark theme
- `ui_flet/dashboard_view.py` - Dashboard with per-row Run buttons
- `ui_flet/accounts_view.py` - Accounts management with inline editing
- `ui_flet/wizard_view.py` - Mass Calibrate (auto-advance) + Mass Test (sequential)
- `ui_flet/templates_view.py` - Live preview, snapshot capture, testing

## Key Features

### Dashboard View
- **Start All**: Run all enabled accounts sequentially
- **Per-Row Run Button**: Execute single account and stop after completion
- **Global Hotkeys**: F7 (Pause/Resume), F8 (Stop)
- **Options**: Auto-collect resource, Insufficient Gas mode, Stop at blend target
- **Live Progress Table**: Real-time status updates per account

### Accounts View
- **Inline Editing**: Edit account details via dialog
- **CRUD Operations**: Add, Edit, Delete, Move Up/Down
- **Per-Account Bio Calibration**: F9 hover-capture for each account's Bio room button
- **Direct Access**: All account fields editable without opening separate dialogs

### Wizard View
- **Mass Calibrate**: Continuous loop starting from first unconfigured item
  - Auto-advances to next item immediately after each save
  - Shows "Step N/M: [item_name]" prompt
  - Back, Skip, Stop controls
- **Mass Test (Sequential)**: Tests all configured items one-by-one with 800ms delay
  - Live progress: "Testing: [item] (N remaining)"
  - Clear pass/fail/skip summary in log
  - Cancellable with Stop button
- **Per-Row Actions**: Recalibrate (F9/ROI), Edit (numeric), Test (single-item verify)

### Templates View
- **Live Preview**: 2 FPS real-time game window capture
- **Snapshot Capture**: Freeze frame for template cropping
- **Template Saving**: Simplified center-crop (64x64) with manual coordinates option
- **Testing**: Template matching and ROI OCR verification

## Thread Safety

All Flet UI updates are thread-safe via callback pattern:
- Bot engine runs in background thread
- Callbacks update UI via Flet's update mechanism
- Global hotkeys (F7, F8, F9) integrate with keyboard library

## Differences from PySide6 Version

**Simplified:**
- Interactive ROI drag-to-crop overlay (requires full window management - noted in UI)
- Complex animations and visual effects (Flet focuses on functional UI)

**Enhanced:**
- **Mass Calibrate auto-advance**: Automatically prompts for next item after save
- **Per-account Run button**: Dashboard table includes individual account execution
- **Cleaner dark theme**: Consistent slate color scheme throughout
- **Shared live log**: Accessible across all views for unified logging

## Color Scheme (Dark Slate)

- **Primary**: `#60A5FA` (Blue)
- **Secondary**: `#38BDF8` (Cyan)
- **Success**: `#4ADE80` (Green)
- **Error**: `#F87171` (Red)
- **Warning**: `#FBBF24` (Yellow)
- **Background**: `#0F1419` (Dark slate)
- **Surface**: `#1E293B` (Slate)
- **Text**: `#F1F5F9` (Light)

## Notes

- Both UI versions (PySide6 and Flet) share the same core modules
- Config files are compatible between versions
- Global hotkeys (F7, F8, F9) work in both versions
- DPI awareness is initialized before app start for both versions
