"""Exact, feed-specific names. Retrosheet codes identify the home field order."""
TEAMS = {
    "Arizona Diamondbacks": "ARI", "Athletics": "ATH", "Atlanta Braves": "ATL",
    "Baltimore Orioles": "BAL", "Boston Red Sox": "BOS", "Chicago Cubs": "CHN",
    "Chicago White Sox": "CHA", "Cincinnati Reds": "CIN", "Cleveland Guardians": "CLE",
    "Cleveland Indians": "CLE", "Colorado Rockies": "COL", "Detroit Tigers": "DET",
    "Houston Astros": "HOU", "Kansas City Royals": "KCA", "Los Angeles Angels": "ANA",
    "Los Angeles Dodgers": "LAN", "Miami Marlins": "MIA", "Milwaukee Brewers": "MIL",
    "Minnesota Twins": "MIN", "New York Mets": "NYN", "New York Yankees": "NYA",
    "Oakland Athletics": "OAK", "Philadelphia Phillies": "PHI", "Pittsburgh Pirates": "PIT",
    "San Diego Padres": "SDN", "San Francisco Giants": "SFN", "Seattle Mariners": "SEA",
    "St. Louis Cardinals": "SLN", "Tampa Bay Rays": "TBA", "Texas Rangers": "TEX",
    "Toronto Blue Jays": "TOR", "Washington Nationals": "WAS",
}

SMARTSTAKE = {name.lower(): code for name, code in TEAMS.items()}
SMARTSTAKE["oakland athletics"] = "ATH"  # 2026 brand retained by this feed
