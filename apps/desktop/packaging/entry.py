"""PyInstaller entry script (a package module can't be the Analysis root)."""
from sitwell_desktop.app import run

if __name__ == "__main__":
    run()
