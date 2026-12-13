"""One configured demonstration property per installation."""
import json
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).parent
CONFIG = json.loads((ROOT / "property.json").read_text())
LOCATION = CONFIG["location"]
ADDRESS = CONFIG["address"]
PLACE_ID = CONFIG.get("place_id", "")
ZONE = ZoneInfo(CONFIG["timezone"])
LOGO = ROOT / "assets" / CONFIG["logo"]
BRAND = ROOT / "assets" / "broadpeak.png"
RESPONSES = ("Compliant", "Non-Compliant", "Unsure")
PRIORITY = ("Critical", "High", "Medium", "Low")
STANDARDS = CONFIG["standards"]
CHECKLIST = {name: rule["question"] for name, rule in STANDARDS.items()}
