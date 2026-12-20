"""Match team names across three sources.

Ratings, results and market prices each spell clubs differently. This module
only accepts spellings it has been told about. A wrong match would put one
club's rating on another club, so an unknown name is skipped and reported.
"""

import unicodedata

# Words that do not help tell clubs apart.
NOISE = {"fc", "afc", "cf", "sc", "ac", "as", "ss", "ssc", "us", "cfc", "acf"}

# Rating-file name -> other spellings.
ALIASES = {
    # England
    "Arsenal": [], "Aston Villa": [], "Brentford": [], "Burnley": [], "Chelsea": [],
    "Everton": [], "Fulham": [], "Liverpool": [], "Middlesbrough": [], "Millwall": [],
    "Portsmouth": [], "Sheffield United": [], "Southampton": [], "Watford": [],
    "Bournemouth": ["AFC Bournemouth"],
    "Brighton": ["Brighton & Hove Albion FC", "Brighton and Hove Albion"],
    "Coventry": ["Coventry City FC"],
    "Crystal Palace": [],
    "Hull": ["Hull City AFC"],
    "Ipswich": ["Ipswich Town FC"],
    "Leeds": ["Leeds United FC"],
    "Man City": ["Manchester City FC"],
    "Man United": ["Manchester United FC"],
    "Newcastle": ["Newcastle United FC"],
    "Nott'm Forest": ["Nottingham Forest FC"],
    "Sunderland": ["Sunderland AFC"],
    "Tottenham": ["Tottenham Hotspur FC"],
    "Birmingham": ["Birmingham City FC"],
    "Blackburn": ["Blackburn Rovers FC"],
    "Bolton": ["Bolton Wanderers FC"],
    "Bristol City": [],
    "Cardiff": ["Cardiff City FC"],
    "Charlton": ["Charlton Athletic FC"],
    "Derby": ["Derby County FC"],
    "Lincoln": ["Lincoln City FC"],
    "Norwich": ["Norwich City FC"],
    "Preston": ["Preston North End FC"],
    "QPR": ["Queens Park Rangers FC"],
    "Stoke": ["Stoke City FC"],
    "Swansea": ["Swansea City AFC"],
    "West Brom": ["West Bromwich Albion FC"],
    "West Ham": ["West Ham United FC"],
    "Wolves": ["Wolverhampton Wanderers FC"],
    "Wrexham": ["Wrexham AFC"],
    # Spain
    "Alaves": ["Deportivo Alavés"],
    "Ath Bilbao": ["Athletic Club", "Athletic Bilbao"],
    "Ath Madrid": ["Club Atlético de Madrid", "Atlético de Madrid", "Atletico Madrid"],
    "Barcelona": ["FC Barcelona"],
    "Betis": ["Real Betis Balompié", "Real Betis"],
    "Celta": ["RC Celta de Vigo", "Celta Vigo", "Celta de Vigo"],
    "Elche": [], "Getafe": [],
    "Espanol": ["RCD Espanyol de Barcelona", "Espanyol"],
    "La Coruna": ["RC Deportivo La Coruña", "Deportivo La Coruña", "RC Deportivo A Coruña",
                  "RC Deportivo de La Coruña"],
    "Levante": ["Levante UD"],
    "Malaga": ["Málaga CF"],
    "Osasuna": ["CA Osasuna"],
    "Santander": ["Real Racing Club de Santander", "Racing Santander"],
    "Real Madrid": [],
    "Sevilla": [],
    "Sociedad": ["Real Sociedad de Fútbol", "Real Sociedad"],
    "Valencia": [],
    "Vallecano": ["Rayo Vallecano de Madrid", "Rayo Vallecano"],
    "Villarreal": [],
    # Italy
    "Atalanta": ["Atalanta BC"],
    "Bologna": ["Bologna FC 1909"],
    "Cagliari": ["Cagliari Calcio"],
    "Como": ["Como 1907"],
    "Fiorentina": [],
    "Frosinone": ["Frosinone Calcio"],
    "Genoa": [],
    "Inter": ["FC Internazionale Milano", "Inter Milan", "Internazionale"],
    "Juventus": [], "Lazio": [], "Lecce": [], "Monza": [], "Napoli": [], "Torino": [],
    "Milan": ["AC Milan"],
    "Parma": ["Parma Calcio 1913"],
    "Roma": ["AS Roma"],
    "Sassuolo": ["US Sassuolo Calcio"],
    "Udinese": ["Udinese Calcio"],
    "Venezia": [],
    # Germany
    "Augsburg": [],
    "Bayern Munich": ["FC Bayern München", "Bayern München"],
    "Dortmund": ["Borussia Dortmund", "BV Borussia 09 Dortmund"],
    "Ein Frankfurt": ["Eintracht Frankfurt"],
    "Elversberg": ["SV 07 Elversberg"],
    "FC Koln": ["1. FC Köln"],
    "Freiburg": ["SC Freiburg"],
    "Hamburg": ["Hamburger SV"],
    "Hoffenheim": ["TSG 1899 Hoffenheim", "TSG Hoffenheim"],
    "Leverkusen": ["Bayer 04 Leverkusen", "Bayer Leverkusen"],
    "M'gladbach": ["Borussia Mönchengladbach"],
    "Mainz": ["1. FSV Mainz 05"],
    "Paderborn": ["SC Paderborn 07"],
    "RB Leipzig": ["Leipzig"],
    "Schalke 04": ["FC Schalke 04"],
    "Stuttgart": ["VfB Stuttgart"],
    "Union Berlin": ["1. FC Union Berlin"],
    "Werder Bremen": ["SV Werder Bremen"],
    # France
    "Angers": ["Angers SCO"],
    "Auxerre": ["AJ Auxerre"],
    "Brest": ["Stade Brestois 29"],
    "Le Havre": ["Le Havre AC"],
    "Le Mans": [],
    "Lens": ["Racing Club de Lens", "RC Lens"],
    "Lille": ["Lille OSC", "LOSC Lille"],
    "Lorient": [],
    "Lyon": ["Olympique Lyonnais"],
    "Marseille": ["Olympique de Marseille"],
    "Monaco": [],
    "Nice": ["OGC Nice"],
    "Paris FC": [],
    "Paris SG": ["Paris Saint-Germain FC", "Paris Saint-Germain", "PSG"],
    "Rennes": ["Stade Rennais FC 1901"],
    "Strasbourg": ["RC Strasbourg Alsace"],
    "Toulouse": [],
    "Troyes": ["ES Troyes AC"],
    # Netherlands
    "Ajax": [],
    "Cambuur": ["SC Cambuur-Leeuwarden", "SC Cambuur"],
    "Den Haag": ["ADO Den Haag"],
    "Willem II": ["Willem II Tilburg"],
    "AZ Alkmaar": ["AZ"],
    "Excelsior": ["SBV Excelsior"],
    "Feyenoord": ["Feyenoord Rotterdam"],
    "For Sittard": ["Fortuna Sittard"],
    "Go Ahead Eagles": [], "Sparta Rotterdam": [],
    "Groningen": [], "Utrecht": [],
    "Heerenveen": ["SC Heerenveen"],
    "Nijmegen": ["NEC", "NEC Nijmegen"],
    "PSV Eindhoven": ["PSV"],
    "Telstar": ["Telstar 1963"],
    "Twente": ["FC Twente '65"],
    "Zwolle": ["PEC Zwolle"],
    # Portugal
    "Academico Viseu": ["Académico de Viseu FC"],
    "Alverca": [], "Arouca": [], "Moreirense": [],
    "Benfica": ["Sport Lisboa e Benfica"],
    "Casa Pia": ["Casa Pia AC"],
    "Estrela": ["CF Estrela da Amadora"],
    "Estoril": ["GD Estoril Praia"],
    "Famalicao": ["FC Famalicão"],
    "Gil Vicente": [],
    "Guimaraes": ["Vitória Guimarães", "Vitória SC"],
    "Maritimo": ["CS Marítimo"],
    "Nacional": ["CD Nacional"],
    "Porto": ["FC Porto"],
    "Rio Ave": ["Rio Ave FC"],
    "Santa Clara": ["CD Santa Clara"],
    "Sp Braga": ["Sporting Clube de Braga", "SC Braga"],
    "Sp Lisbon": ["Sporting Clube de Portugal", "Sporting CP"],
    # Other Champions League regulars
    "AEK": ["AEK Athens", "PAE AEK"],
    "Bodoe Glimt": ["FK Bodø/Glimt", "Bodø/Glimt"],
    "Club Brugge": ["Club Brugge KV"],
    "FC Kobenhavn": ["FC København", "FC Copenhagen"],
    "Fenerbahce": ["Fenerbahçe SK"],
    "Galatasaray": ["Galatasaray SK"],
    "LASK": ["LASK Linz"],
    "Olympiakos": ["PAE Olympiakos SFP", "Olympiacos"],
    "St. Gilloise": ["Royale Union Saint-Gilloise", "Union SG"],
    "Viking": ["Viking FK"],
}


def key(name: str) -> str:
    """Boil a spelling down to a comparable form."""
    text = name.lower().replace("ø", "o").replace("ß", "ss").replace("ı", "i")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("'", "").replace("’", "")
    text = "".join(c if c.isalnum() else " " for c in text)
    words = [w for w in text.split() if w not in NOISE]
    return " ".join(words)


def _build_index() -> dict:
    index = {}
    for canonical, others in ALIASES.items():
        for spelling in [canonical, *others]:
            found = index.setdefault(key(spelling), canonical)
            if found != canonical:
                raise ValueError(f"'{spelling}' matches both {found} and {canonical}")
    return index


INDEX = _build_index()


def resolve(name: str) -> str | None:
    """Return the rating-file name for a club, or None if we do not know it."""
    return INDEX.get(key(name))
