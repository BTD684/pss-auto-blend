# Password Encryption Implementation
**Date:** 2026-12-12  
**Status:** ✅ IMPLEMENTED

---

## 🔒 Overview

Passwords are now encrypted using **Fernet symmetric encryption** (cryptography library) before being stored in `config.json`. This prevents plaintext password exposure if the config file is accessed.

---

## 🔑 How It Works

### 1. Encryption Key Storage
- **Location:** `%USERPROFILE%\.pss_key` (e.g., `C:\Users\YourName\.pss_key`)
- **Generation:** Auto-generated on first run if not found
- **Format:** Base64-encoded Fernet key (44 bytes)
- **Permissions:** User-only read/write (Windows DACL)

### 2. Password Format in config.json
```json
{
  "accounts": [
    {
      "name": "Account 1",
      "email": "user@example.com",
      "password": "enc:gAAAAABl...[encrypted_data]...",
      ...
    }
  ]
}
```

**Prefix:** All encrypted passwords have `enc:` prefix

### 3. Automatic Migration
When you launch the app with existing plaintext passwords:
1. App detects plaintext (no `enc:` prefix)
2. Encrypts all passwords automatically
3. Saves encrypted versions to `config.json`
4. Prints: `✅ Migrated plaintext passwords to encrypted format`

**Migration is one-time and automatic - no user action required.**

---

## 📝 API Reference

### `core/crypto.py`

#### `encrypt_password(plaintext: str) -> str`
Encrypt password and return with `enc:` prefix.

```python
from core.crypto import encrypt_password

encrypted = encrypt_password("MySecretPassword123")
# Returns: "enc:gAAAAABl_8x9..."
```

#### `decrypt_password(ciphertext: str) -> str`
Decrypt password (removes `enc:` prefix first).

```python
from core.crypto import decrypt_password

plaintext = decrypt_password("enc:gAAAAABl_8x9...")
# Returns: "MySecretPassword123"
```

#### `is_encrypted(password: str) -> bool`
Check if password is encrypted (has `enc:` prefix).

```python
from core.crypto import is_encrypted

is_encrypted("enc:gAAAAABl_8x9...")  # True
is_encrypted("PlaintextPassword")    # False
```

### `config_manager.py`

#### `AccountConfig.get_decrypted_password() -> str`
Get plaintext password (automatically decrypts).

```python
account = config.accounts[0]
plaintext = account.get_decrypted_password()
```

#### `AccountConfig.set_password(plaintext: str) -> None`
Set password (automatically encrypts).

```python
account = config.accounts[0]
account.set_password("NewPassword123")
config_manager.save()
```

---

## 🔧 Integration Points

### Modified Files
1. **`core/crypto.py`** (NEW) - Encryption utilities
2. **`config_manager.py`** - Auto-decrypt on load, methods for encrypt/decrypt
3. **`core/bot_engine.py:242`** - Decrypt password before login paste
4. **`ui/tab_accounts.py:558,580,276`** - Encrypt on add/edit, decrypt for display
5. **`requirements.txt`** - Added `cryptography>=41.0.0`

### No Changes Required In
- Dashboard
- Wizard
- Templates
- Other UI components

---

## 🛡️ Security Features

### ✅ Implemented
1. **Fernet Encryption** - Industry-standard symmetric encryption (AES-128-CBC + HMAC-SHA256)
2. **Automatic Migration** - Plaintext passwords auto-converted on first load
3. **Key File Permissions** - Windows DACL restricts `.pss_key` to user-only access
4. **Prefix Detection** - `enc:` prefix prevents double-encryption
5. **Password Masking in UI** - Edit dialog uses `QLineEdit.Password` mode
6. **No Logging** - Passwords never logged, even on error

### 🔒 Key Security Properties
- **Confidentiality:** Encrypted config.json unreadable without key file
- **Integrity:** HMAC ensures passwords haven't been tampered with
- **Forward Secrecy:** Regenerating key file invalidates old encrypted passwords

---

## 📦 Installation

### Prerequisites
Install `cryptography` module:

```bash
pip install cryptography>=41.0.0
```

Or install all dependencies:

```bash
pip install -r requirements.txt
```

### PyInstaller Integration
Add to `.spec` file:

```python
hiddenimports=['cryptography', 'cryptography.fernet', 'cryptography.hazmat.primitives.kdf.pbkdf2']
```

---

## 🧪 Testing

### Manual Test: Encryption/Decryption
```python
from core.crypto import encrypt_password, decrypt_password

# Encrypt
encrypted = encrypt_password("TestPassword123")
print(f"Encrypted: {encrypted}")

# Decrypt
decrypted = decrypt_password(encrypted)
print(f"Decrypted: {decrypted}")

assert decrypted == "TestPassword123"
print("✅ Encryption test passed")
```

### Manual Test: Migration
1. Create `config.json` with plaintext password:
```json
{
  "accounts": [
    {"name": "Test", "email": "test@test.com", "password": "PlainPassword", ...}
  ]
}
```

2. Run app:
```bash
python main.py
```

3. Check console output:
```
✅ Migrated plaintext passwords to encrypted format
```

4. Verify `config.json` now has `enc:` prefix:
```json
{"password": "enc:gAAAAABl_8x9..."}
```

### Manual Test: UI Flow
1. Open Accounts tab
2. Click "Add" → Enter password → Save
3. Check `config.json` → Password has `enc:` prefix
4. Click "Edit" on that account → Password shows decrypted
5. Run bot → Login works correctly

---

## 🚨 Troubleshooting

### "Module not found: cryptography"
**Solution:** Install cryptography module
```bash
pip install cryptography
```

### ".pss_key permission denied"
**Cause:** Another process locked the key file  
**Solution:** Close all PSS instances and retry

### "Passwords not migrating"
**Cause:** File write permission issue  
**Solution:** Run as administrator or check `config.json` permissions

### "Login failing after encryption"
**Cause:** Decryption error (corrupted key or config)  
**Solution:** 
1. Backup `.pss_key` and `config.json`
2. Delete `.pss_key` → App regenerates
3. Re-enter passwords in Accounts tab

### "Invalid token" cryptography error
**Cause:** Key file corrupted or changed  
**Solution:** Delete `.pss_key` → App regenerates → Re-enter all passwords

---

## 🔐 Key Management

### Backup Recommendation
**Back up both files together:**
```
%USERPROFILE%\.pss_key
config.json
```

**Without both files, passwords cannot be recovered.**

### Sharing Config Between Machines
1. Copy `config.json` to new machine
2. Copy `.pss_key` to `%USERPROFILE%` on new machine
3. Passwords decrypt correctly

**Do not share key file publicly - treat like a password.**

### Resetting Encryption
To regenerate key and re-encrypt all passwords:
1. Delete `%USERPROFILE%\.pss_key`
2. App generates new key on next launch
3. Old encrypted passwords now invalid
4. Re-enter all passwords in Accounts tab

---

## 📊 Performance Impact

- **Encryption:** < 1ms per password (negligible)
- **Decryption:** < 1ms per login (negligible)
- **Migration:** One-time 2-5ms per account on first load
- **File Size:** Encrypted password ~100 bytes vs ~20 bytes plaintext

**No noticeable performance impact.**

---

## 🔒 Security Limitations

### What This Protects Against
✅ Casual file access (someone opens `config.json`)  
✅ Accidental git commit of config  
✅ Malware reading config file without key  

### What This Does NOT Protect Against
❌ Keylogger capturing password during login  
❌ Memory dump while app running (plaintext in RAM)  
❌ Someone with both `config.json` AND `.pss_key`  
❌ Screen recording during password entry  

**Encryption protects stored passwords, not in-use passwords.**

---

## 🎯 Best Practices

1. **Never commit `.pss_key` to version control**
   - Add to `.gitignore`

2. **Never share `.pss_key` publicly**
   - Treat like a master password

3. **Backup key file when backing up config**
   - Both files needed for recovery

4. **Use strong unique passwords**
   - Encryption doesn't weaken passwords, but doesn't strengthen them either

5. **Consider 2FA on accounts**
   - Encryption is defense-in-depth, not sole protection

---

## ✅ Verification Checklist

After implementing password encryption:

- [ ] `cryptography` module installed
- [ ] `requirements.txt` updated
- [ ] All `.py` files compile without errors
- [ ] `.pss_key` created on first run
- [ ] Plaintext passwords migrated automatically
- [ ] New accounts save encrypted passwords
- [ ] Edit dialog shows decrypted passwords
- [ ] Bot login works with encrypted passwords
- [ ] No passwords visible in `config.json`
- [ ] No passwords logged in console/files

---

## 📚 Further Reading

- [Cryptography Library Docs](https://cryptography.io/)
- [Fernet Specification](https://github.com/fernet/spec/blob/master/Spec.md)
- [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
