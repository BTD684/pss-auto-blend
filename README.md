# PSS Auto Blend & Resource Manager

Windows desktop automation tool for Pixel Starships game with multi-account management, crew blending, and resource collection.

## ⚠️ Disclaimer

**Educational and Research Purposes Only**

This project is provided for educational purposes to demonstrate:
- Windows desktop automation techniques (Win32 API, SendInput/PostMessage)
- Computer vision with OpenCV and OCR
- Multi-threaded GUI development with PySide6/Qt
- State machine design patterns

**Important Notes:**
- Using automation tools may violate the game's Terms of Service
- Use at your own risk - account bans or penalties may occur
- The authors are not responsible for any consequences of using this software
- Always respect game developers and community guidelines
- Consider supporting the game through legitimate means

**Recommended Use:**
- Personal learning and experimentation
- Understanding automation workflows
- Testing on personal accounts only
- Not for commercial purposes or large-scale operations

## Features

### 🎮 Multi-Account Management
- Encrypted password storage with auto-migration
- Per-account Login buttons for manual debugging
- Account enable/disable toggle
- Customizable crew blend and draw limits per account

### 🤖 Bot Automation
- **7-State Machine**: LOGIN → COLLECT_RESOURCE → SHOP_GAS_DRAW → INSUFFICIENT_GAS → BIO_BLEND → CHECK_DONE → NEXT_ACCOUNT
- Auto resource collection (mineral/gas icons via template matching)
- Gas crew draw with OCR-based counter tracking
- Bio recycling with rarity cycling and blend cap detection
- Insufficient gas handling (auto-collect / blend-first / manual modes)
- F7 Pause/Resume, F8 Stop hotkeys

### 🎯 Calibration Wizard
- Table-based calibration with per-row actions (Recalibrate, Edit, Test)
- F9 hover-capture for points, drag-to-crop for ROIs
- Mass Calibrate: sequential auto-advancing calibration
- Mass Test: sequential testing with live diagnostics
- Delete All Coordinates with confirmation
- Auto-scroll to next unconfigured item

### 🧪 Feature Test Tab
- Isolated testing of individual bot functions
- Account & Login: test login flow, read draw count OCR
- Vision & Template: template matching, tap on template, ROI OCR
- Popup & Readiness: check crew hire, insufficient gas, blend button state
- Bot Actions: collect resource, open bio, cycle rarity, manufacture item

### 📐 Template Management
- Live preview with start/stop (2 FPS)
- Interactive drag-to-crop template editor
- Template matching test with scores and coordinates
- ROI OCR testing with raw + normalized output

### 🔧 Technical Features
- **Input Modes**: SendInput (default, moves cursor) or PostMessage (experimental, no cursor move)
- **DPI Aware**: Per-Monitor V2 with coordinate scaling
- **Thread Safe**: Qt signals for UI updates, background workers for blocking operations
- **OCR**: RapidOCR with 4x upscale + binarization for pixel art
- **Template Matching**: OpenCV TM_CCOEFF_NORMED + NMS

## Requirements

- Python 3.13+
- PySide6
- OpenCV (cv2)
- mss (screen capture)
- RapidOCR + onnxruntime
- pywin32
- keyboard

## Installation

```powershell
pip install -r requirements.txt
```

## Usage

```powershell
python main.py
```

For debug mode with full error logging:
```powershell
python debug_main.py
```

## Configuration

All settings stored in `config.json`:
- Accounts (encrypted passwords)
- Calibrated points and ROIs with reference dimensions
- Runtime settings (window title, thresholds, input mode)

## Hotkeys

- **F7**: Pause/Resume bot
- **F8**: Stop bot
- **F9**: Capture coordinate (in calibration dialogs)

## Architecture

```
├── main.py                 # Entry point (PySide6 UI)
├── config_manager.py       # JSON persistence with encryption
├── core/
│   ├── win_input.py       # Win32 SendInput/PostMessage automation
│   ├── vision.py          # OpenCV + RapidOCR helpers
│   ├── bot_engine.py      # 7-state bot thread
│   └── crypto.py          # Password encryption (Fernet)
├── ui/
│   ├── main_window.py     # 5-tab main window
│   ├── tab_dashboard.py   # Bot controls + account progress
│   ├── tab_accounts.py    # Account CRUD + per-row Login
│   ├── tab_wizard.py      # Calibration wizard
│   ├── tab_templates.py   # Template cropping + testing
│   └── tab_feature_test.py # Isolated function testing
└── assets/templates/       # Template images for matching
```

## License

MIT License - see [LICENSE](LICENSE) file for details.

## Safety Notes

- Always test calibration on a single account first
- Use F8 to stop immediately if bot behaves unexpectedly
- Credentials are encrypted but stored locally - secure your `config.json`
- PostMessage mode is experimental - use SendInput for reliability
