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

# Seed catalog of known flagship screens and audio technologies across major Indian cinema hubs
KNOWN_HYDERABAD_FORMATS = {
    # Hyderabad
    "AMB Cinemas: Gachibowli": [
        "Dolby Cinema 2D", "Barco Flagship Laser Dolby Atmos", "HDR by Barco", "Dolby Atmos", "VIP Screen"
    ],
    "Prasads Multiplex: Hyderabad": [
        "PCX Screen (Prasads Big Screen)", "Dolby Cinema 2D", "Dolby Atmos", "4K Laser Projection", "PCX 3D"
    ],
    "AAA Cinemas: Ameerpet": [
        "Dolby Cinema 2D", "EPIQ / LED Screen Dolby Atmos", "Barco 4K Laser", "Dolby Atmos", "LED Screen"
    ],
    "PVR: Nexus Mall, Kukatpally": [
        "Dolby Cinema 2D", "4DX 3D", "Dolby Atmos", "P[XL] Laser", "2D / 3D"
    ],
    "INOX GVK One, Banjara Hills: Hyderabad": [
        "Dolby Cinema 2D", "Insignia Laser", "Dolby Atmos", "RealD 3D"
    ],
    "Cinepolis: DSL Virtue Mall, Uppal": [
        "Macro XE", "Dolby Atmos", "RealD 3D"
    ],
    "Miraj Cinemas: Shalini Shivani, Kothapet": [
        "Dolby Atmos", "RGB Laser"
    ],
    "PVR: Inorbit Mall, Cyberabad": [
        "IMAX with Laser", "4DX", "Dolby Atmos"
    ],
    "Aparna Cinemas: Nallagandla": [
        "INFINITY VISION DOLBY ATMOS"
    ],

    # Bengaluru
    "PVR: Vega City, Bannerghatta Road": [
        "IMAX with Laser", "4DX 3D", "Dolby Atmos", "RealD 3D"
    ],
    "PVR: Forum Mall, Koramangala": [
        "IMAX 3D", "Gold Class", "Dolby Atmos", "2D"
    ],
    "PVR: Orion Mall, Rajajinagar": [
        "P[XL] Laser Dolby Atmos", "4DX", "RealD 3D"
    ],
    "PVR: Phoenix Marketcity, Whitefield": [
        "IMAX with Laser", "4DX", "Dolby Atmos"
    ],
    "Urvashi Cinema: Lalbagh Road": [
        "4K Dual RGB Laser", "Dolby Atmos 64-Channel", "Giant Screen (Curved)"
    ],
    "Cinepolis: Royal Meenakshi Mall": [
        "VIP Screen", "Dolby Atmos", "RealD 3D"
    ],
    "INOX: Garuda Mall, Magrath Road": [
        "Insignia", "Dolby Atmos", "Laser"
    ],

    # Mumbai
    "PVR: Phoenix Palladium, Lower Parel": [
        "IMAX with Laser", "4DX 3D", "Luxe", "Dolby Atmos"
    ],
    "Maison PVR: Jio World Drive, BKC": [
        "Luxe Screen", "Dolby Atmos", "Laser Projection"
    ],
    "Jio World Plaza: Maison INOX, BKC": [
        "IMAX with Laser", "Insignia", "Dolby Atmos"
    ],
    "PVR: INOX Megaplex, Inorbit Mall Malad": [
        "IMAX with Laser", "4DX", "ScreenX", "MX4D", "ICE Immersive", "Dolby Atmos"
    ],
    "Cinepolis: Viviana Mall, Thane": [
        "IMAX 3D", "4DX", "Dolby Atmos", "VIP"
    ],
    "PVR: Dynamix Mall, Juhu": [
        "Dolby Atmos", "Laser 4K", "2D / 3D"
    ],

    # Delhi-NCR
    "PVR: Priya, Vasant Vihar": [
        "P[XL] Laser", "Dolby Atmos", "All-Laser Projection"
    ],
    "PVR: Director's Cut, Ambience Mall Vasant Kunj": [
        "Platinum Lounge", "Dolby Atmos", "VIP Luxury"
    ],
    "PVR: Select Citywalk, Saket": [
        "IMAX with Laser", "Gold Class", "Dolby Atmos"
    ],
    "PVR: Logix City Center, Noida": [
        "IMAX with Laser", "4DX", "P[XL] Laser", "Dolby Atmos"
    ],
    "PVR: Plaza, Connaught Place": [
        "Heritage Single Screen", "Dolby Atmos", "4K Projection"
    ],
    "Cinepolis: DLF Avenue, Saket": [
        "Macro XE", "Dolby Atmos", "RealD 3D"
    ],

    # Chennai
    "SPI: Sathyam Cinemas, Royapettah": [
        "RDX 4K Laser", "Dolby Atmos", "Sathyam Giant Screen"
    ],
    "SPI: Escape Cinemas, Express Avenue Mall": [
        "Blind / Spot / Streak Screens", "Dolby Atmos"
    ],
    "SPI: Palazzo Cinemas, Nexus Vijaya Mall": [
        "IMAX 3D", "Dolby Atmos", "RDX Laser"
    ],
    "PVR: Grand Galada, Pallavaram": [
        "P[XL] Laser", "Dolby Atmos", "4K Dual Laser"
    ],
    "Vettri Theatres: Chromepet": [
        "RGB 4K Laser", "Dolby Atmos", "V-Concealed Sound"
    ],
    "Rohini Silver Screens: Koyambedu": [
        "Dolby Atmos", "RGB Laser"
    ],

    # Pune & Kochi
    "Cinepolis: Seasons Mall, Magarpatta": [
        "IMAX 3D", "4DX", "VIP Lounge", "Dolby Atmos"
    ],
    "PVR: Phoenix Marketcity, Viman Nagar": [
        "IMAX with Laser", "4DX", "P[XL] Laser"
    ],
    "PVR: Lulu Mall, Edapally": [
        "IMAX with Laser", "4DX 3D", "Dolby Atmos"
    ],
    "Cinepolis: Centre Square Mall": [
        "VIP", "Dolby Atmos", "RealD 3D"
    ],
    "Shenoys Theatre: MG Road": [
        "Dolby Atmos", "4K Laser Projection"
    ]
}


class TheatreProfiler:
    """Extracts, caches, and looks up screen formats per theatre across major Indian cities."""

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
            # Support common aliases across cities
            if any(a in name_clean for a in ["allu", "aaa"]) and any(a in t_name.lower() for a in ["allu", "aaa"]):
                return fmts
            if any(a in name_clean for a in ["mahesh", "amb"]) and any(a in t_name.lower() for a in ["mahesh", "amb"]):
                return fmts
            if "urvashi" in name_clean and "urvashi" in t_name.lower():
                return fmts
            if any(a in name_clean for a in ["sathyam", "escape", "palazzo"]) and any(a in t_name.lower() for a in ["sathyam", "escape", "palazzo"]):
                return fmts
            if any(a in name_clean for a in ["palladium", "jio world", "inorbit malad"]) and any(a in t_name.lower() for a in ["palladium", "jio world", "malad"]):
                return fmts
            if any(a in name_clean for a in ["priya", "select citywalk", "logix"]) and any(a in t_name.lower() for a in ["priya", "select citywalk", "logix"]):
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

