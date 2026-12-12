# Feature Audit & Recommendations
**Date:** 2026-12-12  
**Status:** Audit Complete

---

## 🔍 Unfinished Features Found

### 1. ⚠️ CRITICAL: Plaintext Password Storage
**Location:** `config_manager.py:54`, `config.json`  
**Issue:** Passwords stored in plaintext in JSON file  
**Risk:** High - anyone with file access can read all account passwords  
**Recommendation:** ✅ IMPLEMENT ENCRYPTION (see below)

### 2. ⏸️ Mass Calibrate Back Button
**Location:** `ui/tab_wizard.py:869-873`  
**Status:** Placeholder implementation  
**Current:** Shows "coming soon" message  
**Recommendation:** Implement stack-based navigation to allow going back to previous calibration item

### 3. ⚠️ Bio Blend State: Insufficient Gas Recovery
**Location:** `core/bot_engine.py:447-458`  
**Issue:** DNA < 100 check in blend_first mode works but doesn't track manufacturing count  
**Recommendation:** Add counter to prevent infinite loop if DNA never drops below 100

### 4. ⚠️ Login State: No Verification
**Location:** `core/bot_engine.py:233-263`  
**Issue:** Waits 3s blindly after login, doesn't verify ship screen loaded  
**Recommendation:** Add OCR/template check for ship UI elements before proceeding

### 5. ℹ️ Draw Again Button Reuse
**Location:** `core/bot_engine.py:334`  
**Issue:** Uses same button for first draw and subsequent draws  
**Recommendation:** Verify both buttons exist in calibration, or document they're the same

---

## 🔒 Security Recommendations

### HIGH PRIORITY

1. **Encrypt Passwords** ✅ IMPLEMENTING NOW
   - Use `cryptography.fernet` symmetric encryption
   - Store encryption key separately from config.json
   - Auto-migrate existing plaintext passwords on first load

2. **Secure Config File Permissions**
   - Set file permissions to user-only read/write (Windows ACL)
   - Warn if config.json is world-readable

3. **Add .gitignore Entry**
   - Ensure config.json never committed to git
   - Add debug_dumps/ to .gitignore

### MEDIUM PRIORITY

4. **Mask Passwords in Logs**
   - Never log password values, even on error
   - Use `***` placeholder in diagnostic output

5. **Clear Clipboard After Paste**
   - `fast_paste()` already restores clipboard
   - Consider optional immediate clear for extra security

6. **Session Timeout**
   - Add optional auto-lock after N minutes of inactivity
   - Requires password re-entry to unlock

---

## ⚡ Performance Recommendations

### HIGH IMPACT

1. **Cache Template Loads** ✅ PARTIALLY DONE
   - `_load_template_bgr()` loads from disk every time
   - **Recommendation:** Add LRU cache for frequently used templates (bio_room.png, mineral_icon.png, gas_icon.png)

2. **Reuse Captured Frames**
   - Multiple checks on same frame (OCR, template, color) each capture separately
   - **Recommendation:** Capture once per state, pass image_bgr to all checks

3. **Parallel ROI OCR**
   - Multiple ROI reads done sequentially
   - **Recommendation:** Batch OCR requests for multiple ROIs in parallel

### MEDIUM IMPACT

4. **Debounce Config Saves**
   - Every cell edit in Accounts tab saves immediately
   - **Recommendation:** Debounce saves (500ms delay, cancel on new edit)

5. **Template Matching Resolution**
   - Always matches at full resolution
   - **Recommendation:** Add optional downscale for faster matching (trade accuracy for speed)

---

## 🎨 UI/UX Recommendations

### HIGH IMPACT

1. **Account Progress: Real-Time Blends/Draws Counter**
   - Dashboard table shows "0 / 12" but never updates during run
   - **Recommendation:** Emit signals from bot_engine to update counters in real-time

2. **Wizard: Progress Bar for Mass Calibrate**
   - Only text status, no visual progress indicator
   - **Recommendation:** Add QProgressBar showing N/Total with percentage

3. **Templates: Show Template Preview**
   - Dropdown lists template names but no preview
   - **Recommendation:** Show thumbnail of selected template

### MEDIUM IMPACT

4. **Dashboard: Account Enable Toggle**
   - Must go to Accounts tab to enable/disable
   - **Recommendation:** Add checkbox column in progress table

5. **Wizard: Bulk Import/Export**
   - Calibration can't be shared between installations
   - **Recommendation:** Export/Import calibration to JSON file

6. **Live Log: Filter by Level**
   - All messages mixed together
   - **Recommendation:** Add filter dropdown (All/Info/Warning/Error)

---

## 🐛 Bug Fixes Recommended

### HIGH PRIORITY

1. **Coordinate Scaling: Aspect Ratio Change**
   - Current: Scales X and Y independently
   - **Issue:** If aspect ratio changes (window stretched), clicks misalign
   - **Recommendation:** Warn user if aspect ratio changed > 5%, suggest recalibration

2. **Template Matching: False Positives**
   - No validation after template match (could click wrong area)
   - **Recommendation:** Add color/OCR verification after bio_btn template match

3. **ROI Scaling: Off-by-One**
   - ROI edges may clip by 1 pixel during scaling (rounding)
   - **Recommendation:** Use `round()` instead of `int()` for scaled coords

### MEDIUM PRIORITY

4. **Mass Test: Can't Resume**
   - Stop button halts test but can't resume from where it stopped
   - **Recommendation:** Add "Pause" button that preserves queue position

5. **Crop Widget: No Zoom**
   - Large screenshots hard to crop precisely
   - **Recommendation:** Add zoom controls (scroll wheel or +/- buttons)

---

## 📋 Documentation Needed

1. **User Guide**
   - No documentation on how to use Mass Calibrate
   - No troubleshooting guide for common errors

2. **Calibration Reference**
   - No screenshots showing what each calibration point should target
   - Hard for users to know if they clicked correctly

3. **Config File Format**
   - No schema documentation for manual editing
   - Users don't know what each field does

4. **API Documentation**
   - No docstrings on many public methods
   - Hard for contributors to extend

---

## 🎯 Recommended Priority Order

### IMPLEMENT NOW (This Session)
✅ **1. Password Encryption** - Critical security fix

### IMPLEMENT NEXT (High Priority)
2. Account Progress Real-Time Updates
3. Template Load Caching
4. Login Verification
5. Mass Calibrate Back Button

### IMPLEMENT SOON (Medium Priority)
6. Config Save Debouncing
7. Mass Calibrate Progress Bar
8. Aspect Ratio Warnings
9. Bio Blend Infinite Loop Guard

### NICE TO HAVE (Low Priority)
10. Export/Import Calibration
11. Live Log Filtering
12. Template Preview Thumbnails
13. Session Timeout

---

## 📊 Estimated Implementation Times

| Feature | Time | Complexity |
|---------|------|------------|
| Password Encryption | 30 min | Medium |
| Template Caching | 15 min | Low |
| Real-Time Counters | 20 min | Low |
| Login Verification | 30 min | Medium |
| Mass Calibrate Back | 45 min | Medium |
| Progress Bar | 10 min | Low |
| Aspect Ratio Warnings | 15 min | Low |
| Export/Import | 60 min | High |
| Live Log Filters | 30 min | Medium |
| Documentation | 2-4 hours | Low |

---

## ✅ Already Implemented Well

- Clean UI with consistent theming
- Coordinate scaling for window resize
- ROI-based template matching
- Poll-and-verify for popups
- Debug snapshot utilities
- Mass Calibrate auto-advance
- Inline account editing
- Per-row Run button
- F7/F8 hotkeys
- Multi-template bio_btn matching

---

## 🔐 Implementing Password Encryption Now...
