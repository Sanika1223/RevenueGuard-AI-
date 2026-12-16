import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

def env(name, default=""):
    return os.getenv(name, default).strip()

def flag(name, default="false"):
    return env(name, default).lower() in {"true", "1", "yes"}

def threshold(name, default):
    return int(env(name, str(default))) * 100

def severity(paise):
    medium, high, critical = (threshold("ALERT_MEDIUM_INR", 5000),
                             threshold("ALERT_HIGH_INR", 25000),
                             threshold("ALERT_CRITICAL_INR", 100000))
    if not 0 < medium < high < critical:
        raise ValueError("Invalid alert thresholds: require 0 < medium < high < critical")
    return "Critical" if paise >= critical else "High" if paise >= high else "Medium" if paise >= medium else "Low"
