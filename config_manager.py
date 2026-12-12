from __future__ import annotations
import json
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Dict, List, Optional

from core.crypto import encrypt_password, decrypt_password, is_encrypted

CONSUMABLE_KEYS = ["HP", "STA", "ABL", "ATK", "PLT", "SCI", "RPR", "ENG", "WPN", "RUSH"]

CALIBRATION_POINTS = [
    # Login & Navigation
    ("btn_setting", "Settings / Menu button on main screen"),
    ("btn_account", "Account / Switch Account button"),
    ("inp_email", "Email input field (click 2/3 from left)"),
    ("inp_pass", "Password input field (click 2/3 from left)"),
    ("btn_login", "Login / Confirm login button"),
    # Shop & Crew Draw
    ("btn_shop", "Shop button on main screen"),
    ("btn_crew_draw", "Crew Draw tab in Shop"),
    ("btn_draw_gas", "Draw Crew with Gas button"),
    ("btn_draw_again", "Draw Again button after draw"),
    ("btn_accept_crew", "Accept / OK button to accept Crew"),
    # Bio Recycling
    ("btn_bio", "Bio Recycling room on ship (deprecated - use template)"),
    ("btn_rarity", "Rarity toggle button (COMMON/ELITE...) top-left"),
    ("btn_blend", "BLEND button (when crew available - bright cyan)"),
    ("btn_blend_empty", "BLEND button (when no crew - dim grey)"),
    ("btn_confirm_blend", "Confirm button when blending"),
    ("btn_confirm_manufacture", "Confirm button for manufacturing Consumable"),
    # 10 Consumables
    ("item_hp", "Consumable 1: HP (Shake)"),
    ("item_sta", "Consumable 2: STA (Drink)"),
    ("item_abl", "Consumable 3: ABL (Pill)"),
    ("item_atk", "Consumable 4: ATK (Food)"),
    ("item_plt", "Consumable 5: PLT (Map)"),
    ("item_sci", "Consumable 6: SCI (Brain Juice)"),
    ("item_rpr", "Consumable 7: RPR (Repair Guide)"),
    ("item_eng", "Consumable 8: ENG (Tool Kit)"),
    ("item_wpn", "Consumable 9: WPN (Combat Manual)"),
    ("item_rush", "Consumable 10: RUSH (Growth Supplement)"),
]

CALIBRATION_ROIS = [
    ("roi_draw_count", "Region showing remaining Gas Draw count in Shop"),
    ("roi_insufficient_msg", "Popup message for insufficient Gas (Insufficient Resource)"),
    ("roi_blend_cap", "Region showing Blend Cap counter (e.g. 1/5 or 1/3)"),
    ("roi_dna_amount", "Region showing total DNA amount in Bio Room"),
]


@dataclass
class AccountConfig:
    name: str
    email: str
    password: str  # Stored encrypted with "enc:" prefix
    preferred_consumable: str = "HP"
    crewblend_per_day: int = 12
    max_daily_draws: int = 12
    blend_cap: int = 5
    enabled: bool = True
    btn_bio_x: int = 0  # Per-account Bio room button X coordinate
    btn_bio_y: int = 0  # Per-account Bio room button Y coordinate
    btn_bio_ref_w: int = 0  # Reference width for btn_bio
    btn_bio_ref_h: int = 0  # Reference height for btn_bio

    def get_decrypted_password(self) -> str:
        """Get plaintext password (decrypts if encrypted)."""
        from core.crypto import decrypt_password
        return decrypt_password(self.password)

    def set_password(self, plaintext: str) -> None:
        """Set password (encrypts automatically)."""
        from core.crypto import encrypt_password
        self.password = encrypt_password(plaintext)


@dataclass
class PointColor:
    x: int
    y: int
    rgb: List[int] = field(default_factory=lambda: [0, 0, 0])
    ref_w: int = 0  # Reference client width at calibration
    ref_h: int = 0  # Reference client height at calibration


@dataclass
class RectROI:
    x: int
    y: int
    w: int
    h: int
    ref_w: int = 0  # Reference client width at calibration
    ref_h: int = 0  # Reference client height at calibration


@dataclass
class RuntimeSettings:
    window_title: str = "Pixel Starships"
    auto_collect_resource: bool = True
    insufficient_gas_mode: str = "blend_first"  # auto_collect | blend_first | manual_refill
    stop_at_crewblend_target: bool = False      # False = blend all crew before stopping
    color_tolerance: int = 25
    template_threshold: float = 0.80
    bio_template_path: str = "assets/templates/bio_room.png"  # Global Bio room template
    input_mode: str = "sendinput"  # sendinput (default, most reliable) | postmessage (experimental, no cursor move)


@dataclass
class AppConfig:
    accounts: List[AccountConfig] = field(default_factory=list)
    points: Dict[str, PointColor] = field(default_factory=dict)
    rois: Dict[str, RectROI] = field(default_factory=dict)
    settings: RuntimeSettings = field(default_factory=RuntimeSettings)


class ConfigManager:
    def __init__(self, path: str | Path = "config.json"):
        self.path = Path(path)
        self.config = self.load()

    def load(self) -> AppConfig:
        if not self.path.exists():
            cfg = AppConfig()
            self._save_obj(cfg)
            return cfg
        raw = json.loads(self.path.read_text(encoding="utf-8"))

        # Load accounts with password decryption and auto-migration
        accounts = []
        needs_migration = False
        for acc_data in raw.get("accounts", []):
            password = acc_data.get("password", "")

            # Migrate plaintext passwords to encrypted
            if password and not is_encrypted(password):
                acc_data["password"] = encrypt_password(password)
                needs_migration = True

            accounts.append(AccountConfig(**acc_data))

        points = {k: PointColor(**v) for k, v in raw.get("points", {}).items()}
        rois = {k: RectROI(**v) for k, v in raw.get("rois", {}).items()}
        settings = RuntimeSettings(**raw.get("settings", {}))

        cfg = AppConfig(accounts=accounts, points=points, rois=rois, settings=settings)

        # Auto-save if passwords were migrated
        if needs_migration:
            self._save_obj(cfg)
            print("✅ Migrated plaintext passwords to encrypted format")

        return cfg

    def save(self) -> None:
        """Save config with exception handling and validation."""
        try:
            self._save_obj(self.config)
        except Exception as e:
            print(f"❌ CRASH on save: {type(e).__name__}: {e}")
            import traceback
            traceback.print_exc()
            raise

    def _save_obj(self, cfg: AppConfig) -> None:
        """Serialize and write config to disk."""
        try:
            # Convert to dict with proper nested serialization
            data = asdict(cfg)

            # Serialize to JSON with validation
            json_str = json.dumps(data, indent=2, ensure_ascii=False)

            # Write atomically (write to temp file, then rename)
            temp_path = self.path.with_suffix('.tmp')
            temp_path.write_text(json_str, encoding="utf-8")
            temp_path.replace(self.path)

        except TypeError as e:
            print(f"❌ JSON serialization failed: {e}")
            print(f"Config dump: {cfg}")
            raise
        except Exception as e:
            print(f"❌ Save failed: {type(e).__name__}: {e}")
            raise
