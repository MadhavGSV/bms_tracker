"""Theatre Format Profiler for Indian Cinemas across major metro hubs.

Scans movie showtimes across BookMyShow to build and maintain a catalog of
which theatres support which screen and sound formats (e.g. Dolby Atmos, PCX, IMAX, 4DX, LED).
Organized by city with flagship cinemas and unique premium formats per metropolitan region.
"""

from __future__ import annotations
import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

logger = logging.getLogger("bms_monitor.theatre_profiler")

THEATRE_FORMATS_FILE = Path("theatre_formats.json")

# Catalog of known flagship screens and audio technologies per metro region
KNOWN_CITY_THEATRES: Dict[str, Dict[str, List[str]]] = {
    "hyderabad": {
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
        "Cinepolis: TNR North City, Suchitra, Hyderabad": [
            "Macro XE", "Dolby Atmos"
        ],
        "Cinepolis: Lulu Mall, Hyderabad": [
            "4K Laser", "2K Laser Dolby 7.1"
        ],
        "PVR Lakeshore PXL 4K Laser ATMOS DTS-X Y Junction": [
            "P[XL] Laser", "Dolby Atmos"
        ],
        "Asian Cinemart: RC Puram": [
            "4K Dolby 7.1"
        ],
        "Asian M Cube Mall: Attapur": [
            "Dolby 7.1"
        ],
        "Asian Cineplanet Multiplex: Kompally": [
            "Laser 4K", "Dolby Atmos"
        ],
        "INOX: Sattva Necklace Mall, Kavadiguda": [
            "Dolby Atmos", "Laser"
        ],
        "PVR: Atrium Gachibowli, Hyderabad": [
            "Dolby Atmos", "Laser"
        ],
        "PVR Superplex Inorbit: LUXE, PXL, 4DX: Cyberabad": [
            "P[XL] Laser", "LUXE", "4DX"
        ],
        "Miraj Cinemas: A2A Central Mall, Balanagar": [
            "Dolby Atmos"
        ],
        "INOX: Odeon 4K, LASER, ATMOS, DTS-X: RTC X Roads": [
            "Dolby Atmos", "Laser 4K"
        ],
        "Tivoli Cinemas: Secunderabad": [
            "Laser Dolby 7.1"
        ],
        "PVR: Preston, Gachibowli Hyderabad": [
            "Dolby Atmos"
        ],
        "Aparna Cinemas: Shamshabad": [
            "Infinity Vision Dolby Atmos", "Barco Dolby 7.1"
        ],
        "PVR ICON: Hitech, Madhapur, Hyderabad": [
            "Dolby Atmos", "Laser"
        ],
        "Platinum Movietime Cinema: Gachibowli SLN Terminus": [
            "Recliner VIP", "Dolby 7.1"
        ]
    },

    "bengaluru": {
        "Urvashi Cinema: Lalbagh Road": [
            "4K Dual RGB Laser", "Dolby Atmos 64-Channel", "Giant Screen (Curved)"
        ],
        "PVR: Vega City, Bannerghatta Road": [
            "IMAX with Laser", "4DX 3D", "Dolby Atmos", "RealD 3D"
        ],
        "PVR: Orion Mall, Rajajinagar": [
            "P[XL] Laser Dolby Atmos", "4DX", "RealD 3D"
        ],
        "PVR: Forum Mall, Koramangala": [
            "IMAX 3D", "Gold Class", "Dolby Atmos", "2D"
        ],
        "PVR: Phoenix Marketcity, Whitefield": [
            "IMAX with Laser", "4DX", "Dolby Atmos"
        ],
        "INOX: Garuda Mall, Magrath Road": [
            "Insignia", "Dolby Atmos", "Laser"
        ],
        "Cinepolis: Royal Meenakshi Mall": [
            "VIP Screen", "Dolby Atmos", "RealD 3D"
        ],
        "PVR: Nexus Mall, Koramangala": [
            "Gold Class", "Dolby Atmos", "2D / 3D"
        ],
        "PVR: VR Bengaluru, Whitefield": [
            "Gold Class", "Dolby Atmos", "IMAX"
        ],
        "Cinepolis: Forum Shantiniketan, Whitefield": [
            "Dolby Atmos", "VIP Screen", "RealD 3D"
        ],
        "INOX: Mantri Square Mall, Malleshwaram": [
            "Insignia", "Dolby Atmos", "Laser"
        ],
        "Mukta A2 Cinemas: Jayanagar": [
            "Dolby 7.1", "Laser Projection"
        ],
        "Gopalan Cinemas: Arcade Mall, Mysore Road": [
            "Dolby Atmos", "2D"
        ],
        "PVR: Global Malls, Rajajinagar": [
            "Dolby Atmos", "Laser 4K"
        ],
        "Cinepolis: SJR Bengaluru Central, Bellandur": [
            "Dolby 7.1", "VIP"
        ]
    },

    "mumbai": {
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
        "PVR: Oberoi Mall, Goregaon": [
            "Dolby Atmos", "P[XL] Laser", "RealD 3D"
        ],
        "INOX: R-City Mall, Ghatkopar": [
            "IMAX with Laser", "Insignia", "Dolby Atmos"
        ],
        "PVR: Infiniti Mall, Andheri": [
            "4DX 3D", "Dolby Atmos"
        ],
        "Cinepolis: Seawoods Grand Central, Navi Mumbai": [
            "Macro XE", "Dolby Atmos", "RealD 3D"
        ],
        "PVR: Market City, Kurla": [
            "4DX", "Gold Class", "Dolby Atmos"
        ],
        "Miraj Cinemas: Wadala": [
            "Dolby Atmos", "RGB Laser"
        ],
        "Sterling Cineplex: Fort, South Mumbai": [
            "Dolby 7.1", "Laser 4K"
        ]
    },

    "national-capital-region-ncr": {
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
        "PVR: Ambience Mall, Gurgaon": [
            "IMAX with Laser", "Gold Class", "4DX", "Dolby Atmos"
        ],
        "INOX: Nehru Place": [
            "Insignia", "Laser", "Dolby Atmos"
        ],
        "PVR: Vegas Mall, Dwarka": [
            "IMAX with Laser", "4DX", "Luxe"
        ],
        "Cinepolis: Grand Venice Mall, Greater Noida": [
            "Macro XE", "4DX", "Dolby Atmos"
        ],
        "Miraj Cinemas: Subhash Nagar": [
            "Dolby Atmos", "RGB Laser"
        ],
        "Delite Cinema: Asaf Ali Road": [
            "Heritage Dolby Atmos", "Diamond Screen"
        ]
    },

    "chennai": {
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
        "PVR: VR Chennai, Anna Nagar": [
            "P[XL] Laser", "Dolby Atmos", "4DX"
        ],
        "AGS Cinemas: T. Nagar": [
            "Dolby Atmos 4K Laser"
        ],
        "INOX: The Marina Mall, OMR": [
            "Insignia", "Dolby Atmos", "Laser"
        ],
        "Devi Cineplex: Mount Road": [
            "Dolby 7.1", "Laser 4K"
        ],
        "Kamala Cinemas: Vadapalani": [
            "Dolby Atmos", "Laser Projection"
        ]
    },

    "pune": {
        "Cinepolis: Seasons Mall, Magarpatta": [
            "IMAX 3D", "4DX", "VIP Lounge", "Dolby Atmos"
        ],
        "PVR: Phoenix Marketcity, Viman Nagar": [
            "IMAX with Laser", "4DX", "P[XL] Laser"
        ],
        "INOX: Bund Garden Road": [
            "Insignia", "Dolby Atmos", "Laser"
        ],
        "PVR: The Pavillion Mall, SB Road": [
            "P[XL] Laser", "Gold Class", "Dolby Atmos"
        ],
        "Cinepolis: Westend Mall, Aundh": [
            "Macro XE", "VIP Screen", "Dolby Atmos"
        ],
        "E-Square: University Road": [
            "Dolby Atmos", "Giant Screen"
        ]
    },

    "kochi": {
        "PVR: Lulu Mall, Edapally": [
            "IMAX with Laser", "4DX 3D", "Dolby Atmos"
        ],
        "Cinepolis: Centre Square Mall": [
            "VIP", "Dolby Atmos", "RealD 3D"
        ],
        "Shenoys Theatre: MG Road": [
            "Dolby Atmos", "4K Laser Projection"
        ],
        "PVR: Forum Mall, Maradu": [
            "P[XL] Laser", "Dolby Atmos"
        ],
        "Kavitha Theatre: MG Road": [
            "Dolby 7.1", "4K Laser"
        ]
    },

    "kolkata": {
        "PVR: South City Mall": ["IMAX with Laser", "Gold Class", "Dolby Atmos"],
        "INOX: Quest Mall": ["Insignia", "Laser", "Dolby Atmos"],
        "Cinepolis: Acropolis Mall": ["Macro XE", "Dolby Atmos"],
        "PVR: Mani Square": ["4DX", "Dolby Atmos"],
        "Star Theatre: Bidhan Sarani": ["Heritage Screen", "Dolby 7.1"]
    },

    "ahmedabad": {
        "PVR: Palladium Mall, Thaltej": ["IMAX with Laser", "Luxe", "Dolby Atmos"],
        "Cinepolis: Alpha One, Vastrapur": ["VIP Screen", "4DX", "Dolby Atmos"],
        "Wide Angle: SG Highway": ["Dolby Atmos", "4K Laser"],
        "PVR: Acropolis Mall": ["4DX", "Dolby Atmos"]
    },

    "chandigarh": {
        "PVR: Elante Mall": ["IMAX with Laser", "4DX", "P[XL] Laser", "Dolby Atmos"],
        "Cinepolis: Jagat Mall": ["VIP Screen", "Dolby Atmos"],
        "PVR: Centra Mall": ["Dolby Atmos", "Laser"]
    }
}

# Unique screen/sound formats available per city
CITY_FORMATS: Dict[str, List[str]] = {
    "hyderabad": [
        "Dolby Cinema 2D", "Dolby Atmos", "PCX Screen", "EPIQ Screen", "IMAX",
        "4DX", "P[XL] Laser", "Barco Laser", "LED Screen", "Insignia Laser",
        "Macro XE", "RealD 3D", "2D", "3D"
    ],
    "bengaluru": [
        "4K Dual RGB Laser", "Giant Screen (Curved)", "Dolby Atmos", "IMAX",
        "4DX", "P[XL] Laser", "Gold Class", "Insignia", "VIP Screen",
        "RealD 3D", "2D", "3D"
    ],
    "mumbai": [
        "IMAX", "4DX", "ScreenX", "ICE Immersive", "MX4D", "Luxe Screen",
        "Insignia", "VIP", "Dolby Atmos", "Laser 4K", "RealD 3D", "2D", "3D"
    ],
    "national-capital-region-ncr": [
        "P[XL] Laser", "Platinum Lounge", "IMAX", "4DX", "Director's Cut",
        "Macro XE", "Heritage Single Screen", "Dolby Atmos", "RealD 3D", "2D", "3D"
    ],
    "chennai": [
        "RDX 4K Laser", "Sathyam Giant Screen", "Blind / Spot Screens", "V-Concealed Sound",
        "RGB 4K Laser", "IMAX", "P[XL] Laser", "Dolby Atmos", "RealD 3D", "2D", "3D"
    ],
    "pune": [
        "IMAX", "4DX", "VIP Lounge", "P[XL] Laser", "Insignia", "Macro XE",
        "Dolby Atmos", "RealD 3D", "2D", "3D"
    ],
    "kochi": [
        "IMAX", "4DX", "VIP", "4K Laser Projection", "P[XL] Laser", "Dolby Atmos",
        "RealD 3D", "2D", "3D"
    ],
    "kolkata": ["IMAX", "4DX", "Insignia", "Macro XE", "Dolby Atmos", "2D", "3D"],
    "ahmedabad": ["IMAX", "4DX", "Luxe Screen", "VIP Screen", "Dolby Atmos", "2D", "3D"],
    "chandigarh": ["IMAX", "4DX", "P[XL] Laser", "VIP Screen", "Dolby Atmos", "2D", "3D"]
}

# Alias for backward compatibility
KNOWN_HYDERABAD_FORMATS: Dict[str, List[str]] = {}
for _c_dict in KNOWN_CITY_THEATRES.values():
    KNOWN_HYDERABAD_FORMATS.update(_c_dict)


def _canonical_city_key(city: str) -> str:
    c = city.lower().strip()
    if c in ["delhi", "delhi-ncr", "ncr", "national-capital-region-ncr"]:
        return "national-capital-region-ncr"
    if c in ["bangalore", "bengaluru"]:
        return "bengaluru"
    return c


class TheatreProfiler:
    """Extracts, caches, and looks up screen formats per theatre across major Indian cities."""

    def __init__(self, filepath: Path = THEATRE_FORMATS_FILE):
        self.filepath = filepath
        self.theatres: Dict[str, List[str]] = {}
        self.city_theatres: Dict[str, Dict[str, List[str]]] = {}
        self.load()

    def load(self):
        """Loads cached theatre formats from JSON file, initializing with known standards."""
        self.theatres = {k: list(v) for k, v in KNOWN_HYDERABAD_FORMATS.items()}
        self.city_theatres = {
            c: {t: list(f) for t, f in t_dict.items()}
            for c, t_dict in KNOWN_CITY_THEATRES.items()
        }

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
                        # Default untracked learned theatres to Hyderabad
                        if "hyderabad" in self.city_theatres and t_name not in self.city_theatres["hyderabad"]:
                            self.city_theatres["hyderabad"][t_name] = fmts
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

    def update_from_shows_summary(self, shows_filepath: Path = Path("current_shows.json"), city: Optional[str] = None):
        """Learns new formats by analyzing current_shows.json."""
        if not shows_filepath.exists():
            return

        target_city = _canonical_city_key(city or "hyderabad")
        try:
            with open(shows_filepath, "r", encoding="utf-8") as f:
                data = json.load(f)

            for d_str, d_data in data.get("dates", {}).items():
                for t_name, t_data in d_data.get("theatres", {}).items():
                    if t_name not in self.theatres:
                        self.theatres[t_name] = []
                    if target_city not in self.city_theatres:
                        self.city_theatres[target_city] = {}
                    if t_name not in self.city_theatres[target_city]:
                        self.city_theatres[target_city][t_name] = []

                    for show in t_data.get("shows", []):
                        attr = show.get("attributes", "").strip()
                        if attr:
                            if attr not in self.theatres[t_name]:
                                self.theatres[t_name].append(attr)
                            if attr not in self.city_theatres[target_city][t_name]:
                                self.city_theatres[target_city][t_name].append(attr)

            self.save()
        except Exception as e:
            logger.warning(f"Error learning formats from {shows_filepath}: {e}")

    def get_theatres_for_city(self, city: str) -> Dict[str, List[str]]:
        """Returns known theatres and formats for a specific city."""
        key = _canonical_city_key(city)
        return self.city_theatres.get(key, self.city_theatres.get("hyderabad", {}))

    def get_formats_for_city(self, city: str) -> List[str]:
        """Returns unique screen formats available in a specific city."""
        key = _canonical_city_key(city)
        if key in CITY_FORMATS:
            return CITY_FORMATS[key]
        return CITY_FORMATS["hyderabad"]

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
            if any(a in name_clean for a in ["seasons", "phoenix marketcity"]) and any(a in t_name.lower() for a in ["seasons", "phoenix"]):
                return fmts
            if any(a in name_clean for a in ["lulu", "shenoys"]) and any(a in t_name.lower() for a in ["lulu", "shenoys"]):
                return fmts
        return ["Standard 2D"]

    def find_theatres_with_format(self, format_keyword: str, city: Optional[str] = None) -> List[str]:
        """Finds all theatres offering a specific format (e.g. 'Dolby', 'PCX', 'IMAX', '4DX')."""
        kw = format_keyword.lower().strip()
        source = self.get_theatres_for_city(city) if city else self.theatres
        results = []
        for t_name, fmts in source.items():
            for f in fmts:
                if kw in f.lower():
                    results.append(t_name)
                    break
        return results

    def get_paginated_theatres(self, city: str, page: int = 1, page_size: int = 6) -> Tuple[List[str], int, int]:
        """Returns (theatres_on_page, current_page, total_pages) for the specified city."""
        theatres = sorted(list(self.get_theatres_for_city(city).keys()))
        if not theatres:
            return [], 1, 1
        total_pages = max(1, (len(theatres) + page_size - 1) // page_size)
        current_page = max(1, min(page, total_pages))
        start_idx = (current_page - 1) * page_size
        end_idx = start_idx + page_size
        return theatres[start_idx:end_idx], current_page, total_pages

    def to_dict(self, city: Optional[str] = None) -> Dict[str, List[str]]:
        if city:
            return self.get_theatres_for_city(city)
        return self.theatres


# Global instance
theatre_profiler = TheatreProfiler()
