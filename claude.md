\# PSS Auto Blend \& Resource Manager (Windows Standalone EXE)



\## Target Environment

\- Game: Pixel Starships (Steam PC version, window title: "Pixel Starships").

\- Input: Win32 SendInput + relative coordinates from window client top-left (`GetClientRect` / `ClientToScreen`), DPI-aware (`SetProcessDpiAwarenessContext(-4)`).



\## Tech Stack

\- Python 3.13, PySide6 (4-tab GUI), OpenCV + mss (screen capture, color check, template matching + NMS), `rapidocr` + `onnxruntime` (`from rapidocr import RapidOCR`, read `result.txts`, upscale 4x INTER\_NEAREST + binarization), PyInstaller (single .exe).



\## Directory Structure

\- `main.py`: Entry point, DPI init, launches MainWindow.

\- `config\_manager.py`: JSON persistence (`config.json`) for accounts, points/colors, ROIs, runtime settings.

\- `core/win\_input.py`: Window finder ("Pixel Starships"), client-relative <-> screen coordinate converter, SendInput click/drag/paste.

\- `core/vision.py`: `mss` capture, RGB/HSV check, OpenCV `TM\_CCOEFF\_NORMED` + NMS for resource icons (`mineral\_icon.png`, `gas\_icon.png`), `rapidocr` helper for `draw\_count`, `blend\_cap`, `dna\_amount`, `insufficient\_msg`.

\- `core/bot\_engine.py`: QThread 7-state machine (`LOGIN -> COLLECT\_RESOURCE -> SHOP\_GAS\_DRAW -> INSUFFICIENT\_GAS -> BIO\_BLEND -> CHECK\_DONE -> NEXT\_ACCOUNT`), global F8 stop.

\- `ui/`: `tab\_dashboard.py`, `tab\_accounts.py`, `tab\_wizard.py` (Always-on-Top F9 step-by-step calibrator), `tab\_templates.py` (ROI/icon cropper \& live logs).

\- `assets/templates/`: `mineral\_icon.png`, `gas\_icon.png`.



\## Key Game Rules (Verified)

\- `btn\_rarity` cycles through rarities sequentially on click (no dropdown).

\- `btn\_blend` active (bright cyan) = crew available; dim grey-blue = empty.

\- Blend cap (`2..5`, shown as `x/3` or `x/5`) resets to `0` after manufacturing ANY consumable item.

\- Default behavior: blend ALL available crew across all rarities (`blend\_all=True`); `crewblend\_per\_day` tracks daily target/progress per account (optional stop cap).

\- Confirm dialogs (Blend / Manufacture) may have 0–3s protection; poll-click confirm until popup disappears.

\- Residual DNA >= 100 raises Gas Crew Draw price; in "Blend First" insufficient-gas recovery, craft items until DNA < 100 before returning to Shop.



\## Working Style

\- Only create/modify files explicitly requested in the current task.

\- Keep code modular, type-annotated, and thread-safe (communicate with UI strictly via Qt Signals).


## Coordinate & Verification Rules (Updated)
- Coordinate system is strictly relative to the game window's **client area** `(client_x, client_y)` (top-left `(0, 0)` of the game client rect, NOT raw Windows display/screen coordinates), converted to screen coordinates only at the exact moment of input/capture with Per-Monitor V2 DPI awareness.
- Do not rely on blind sequential clicks for Login, Crew Draw, or Bio Recycling: verify screen/button states and text/labels via `RapidOCR` (`read_roi_text`) and/or OpenCV template/color matching, polling with short timeouts instead of fixed blind delays.
- Calibration UI must support single-item editing (re-pick any individual point/ROI without resetting others), smooth visual feedback/animations, and automatic scroll/advance to the next unregistered/next item after saving.
- Template tab must include an interactive mouse drag-to-crop UI on the captured game frame to save templates directly.




