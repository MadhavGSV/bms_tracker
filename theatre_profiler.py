"""Theatre Format Profiler for Hyderabad Cinemas.

Scans movie showtimes across BookMyShow to build and maintain a catalog of
which theatres support which screen and sound formats (e.g. Dolby Atmos, PCX, IMAX, 4DX, LED).
"""

from __future__ import annotations
import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Set

logger = logging.getLogger("bms_monitor.theatre_profiler")

THEATRE_FORMATS_FILE = Path("theatre_formats.json")

# Seed catalog of known Hyderabad flagship screens and audio technologies
KNOWN_HYDERABAD_FORMATS = {
    "AMB Cinemas: Gachibowli": [
        "Dolby Cinema 2D",
        "Barco Flagship Laser Dolby Atmos",
        "HDR by Barco",
        "Dolby Atmos",
        "VIP Screen"
    ],
    "Prasads Multiplex: Hyderabad": [
        "PCX Screen (Prasads Big Screen)",
        "Dolby Cinema 2D",
        "Dolby Atmos",
        "4K Laser Projection",
        "PCX 3D"
    ],
    "AAA Cinemas: Ameerpet": [
        "Dolby Cinema 2D",
        "EPIQ / LED Screen Dolby Atmos",
        "Barco 4K Laser",
        "Dolby Atmos"
    ],
    "PVR: Nexus Mall, Kukatpally": [
        "Dolby Cinema 2D",
        "4DX 3D",
        "Dolby Atmos",
        "P[XL] Laser",
        "2D / 3D"
    ],
    "INOX GVK One, Banjara Hills: Hyderabad": [
        "Dolby Cinema 2D",
        "Insignia Laser",
        "Dolby Atmos",
        "RealD 3D"
    ],
    "Cinepolis: DSL Virtue Mall, Uppal": [
        "Macro XE",
        "Dolby Atmos",
        "RealD 3D"
    ],
    "Miraj Cinemas: Shalini Shivani, Kothapet": [
        "Dolby Atmos",
        "RGB Laser"
    ],
    "PVR: Inorbit Mall, Cyberabad": [
        "IMAX with Laser",
        "4DX",
        "Dolby Atmos"
    ]
}


class TheatreProfiler:
    """Extracts, caches, and looks up screen formats per theatre in Hyderabad."""

    def __init__(self, filepath: Path = THEATRE_FORMATS_FILE):
        self.filepath = filepath
        self.theatres: Dict[str, List[str]] = {}
        self.load()

    def load(self):
        """Loads cached theatre formats from JSON file, initializing with known standards."""
        self.theatres = {k: list(v) for k, v in KNOWN_HYDERABAD_FORMATS.items()}
        if self.filepath.exists():
            try:
                with open(self.filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for t_name, fmts in data.items():
                        if t_name not in self.theatres:
                            self.theatres[t_name] = []
                        for fmt in fmts:
                            if fmt and fmt not in self.theatres[t_name]:
                                self.theatres[t_name].append(fmt)
            except Exception as e:
                logger.warning(f"Could not load {self.filepath}: {e}")

    def save(self):
        """Saves theatre formats to JSON file."""
        try:
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(self.theatres, f, indent=2)
            logger.info(f"Saved {len(self.theatres)} theatre format profiles to {self.filepath}")
        except Exception as e:
            logger.warning(f"Failed to save {self.filepath}: {e}")

    def update_from_shows_summary(self, shows_filepath: Path = Path("current_shows.json")):
        """Learns new formats by analyzing current_shows.json."""
        if not shows_filepath.exists():
            return

        try:
            with open(shows_filepath, "r", encoding="utf-8") as f:
                data = json.load(f)

            for d_str, d_data in data.get("dates", {}).items():
                for t_name, t_data in d_data.get("theatres", {}).items():
                    if t_name not in self.theatres:
                        self.theatres[t_name] = []

                    for show in t_data.get("shows", []):
                        attr = show.get("attributes", "").strip()
                        if attr and attr not in self.theatres[t_name]:
                            self.theatres[t_name].append(attr)

            self.save()
        except Exception as e:
            logger.warning(f"Error learning formats from {shows_filepath}: {e}")

    def get_formats_for_theatre(self, theatre_name: str) -> List[str]:
        """Returns known formats for a given theatre."""
        name_clean = theatre_name.lower().strip()
        for t_name, fmts in self.theatres.items():
            if name_clean in t_name.lower() or t_name.lower() in name_clean:
                return fmts
            # Support common aliases
            if any(a in name_clean for a in ["allu", "aaa"]) and any(a in t_name.lower() for a in ["allu", "aaa"]):
                return fmts
            if any(a in name_clean for a in ["mahesh", "amb"]) and any(a in t_name.lower() for a in ["mahesh", "amb"]):
                return fmts
        return ["Standard 2D"]

    def find_theatres_with_format(self, format_keyword: str) -> List[str]:
        """Finds all theatres offering a specific format (e.g. 'Dolby', 'PCX', 'IMAX', '4DX')."""
        kw = format_keyword.lower().strip()
        results = []
        for t_name, fmts in self.theatres.items():
            for f in fmts:
                if kw in f.lower():
                    results.append(t_name)
                    break
        return results

    def to_dict(self) -> Dict[str, List[str]]:
        return self.theatres


# Global instance
theatre_profiler = TheatreProfiler()

