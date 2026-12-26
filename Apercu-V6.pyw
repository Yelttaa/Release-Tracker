"""Aperçu autonome de Release Tracker, sans connexion ni installation."""
from pathlib import Path
import runpy
import sys

source = Path(__file__).with_name("Receiver.py")
sys.argv = [str(source), "--preview"]
runpy.run_path(str(source), run_name="__main__")
