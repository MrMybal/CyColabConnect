"""PyInstaller entry point; packaged applications need no external Python/uv."""

from multiprocessing import freeze_support

from colabconnect.main import main

if __name__ == "__main__":
    freeze_support()
    main()
