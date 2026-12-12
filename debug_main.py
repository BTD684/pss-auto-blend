"""Debug wrapper for main.py with full error logging."""

import sys
import traceback
from pathlib import Path

# Enable detailed exception handling
def excepthook(exc_type, exc_value, exc_tb):
    """Custom exception handler to catch all crashes."""
    print("\n" + "="*60)
    print("CRASH DETECTED - Full Stack Trace:")
    print("="*60)
    traceback.print_exception(exc_type, exc_value, exc_tb)
    print("="*60)

    # Also write to file
    with open("crash_log.txt", "a", encoding="utf-8") as f:
        f.write("\n" + "="*60 + "\n")
        f.write("CRASH at " + str(Path(__file__).name) + "\n")
        f.write("="*60 + "\n")
        traceback.print_exception(exc_type, exc_value, exc_tb, file=f)
        f.write("="*60 + "\n")

    input("\nPress Enter to exit...")
    sys.exit(1)

sys.excepthook = excepthook

# Import and run main
if __name__ == "__main__":
    try:
        from main import main
        sys.exit(main())
    except Exception as e:
        print(f"\nFatal error during startup: {e}")
        traceback.print_exc()
        input("\nPress Enter to exit...")
        sys.exit(1)
