"""Map team names (and ESPN team ids) from outside sources onto our canonical Division I names.

Barttorvik, CollegeBasketballData, The Odds API and Kalshi each spell schools their own way ("Connecticut",
"UConn Huskies", "Saint Mary's Gaels", "Texas A&M-Corpus Christi"). ``TeamIndex`` resolves a name to exactly one
canonical team from, in order:

1. the name itself or a recorded alias (``name_mappings``, the scoreboard's ESPN aliases, ``SOURCE_ALIASES``);
2. ESPN's team catalog (``frontend/src/data/teamThemes.json``): school name, school + nickname ("Duke Blue
   Devils"), and ESPN team id;
3. conservative spelling variants ("St." / "State", "Saint" / "St.", a dropped "University");
4. the same after dropping a trailing ESPN nickname ("Wichita St Shockers" -> "Wichita St" -> Wichita State).

A name that could mean two teams resolves to nothing, and everything unresolved is counted in ``unmatched`` so an
import can report it. Nothing here guesses from a similar-looking name.
"""
from collections import Counter
import re

from utility.game_broadcasts import alias_index, name_key

# Source spelling -> our canonical name, for spellings no recorded mapping or ESPN catalog entry covers.
# Verified against each source's full team list (tests/test_external_teams.py).
SOURCE_ALIASES = {
    # Barttorvik
    'Connecticut': 'UConn', 'North Carolina': 'UNC', 'Pittsburgh': 'Pitt', 'Mississippi': 'Ole Miss',
    'Southern California': 'USC', 'Massachusetts': 'UMass', 'UMass Lowell': 'UMass-Lowell',
    'Louisiana Monroe': 'Louisiana-Monroe', 'Arkansas Pine Bluff': 'Arkansas-Pine Bluff',
    'Texas A&M Corpus Chris': 'Texas A&M-Corpus Christi', 'Texas A&M Corpus Christi': 'Texas A&M-Corpus Christi',
    'UT Rio Grande Valley': 'Texas-Rio Grande Valley', 'Tennessee Martin': 'UT-Martin',
    'SIU Edwardsville': 'SIU-Edwardsville', 'Southeast Missouri St.': 'Southeast Missouri State',
    'Cal St. Bakersfield': 'Cal State Bakersfield', 'Cal St. Fullerton': 'Cal State Fullerton',
    'Cal St. Northridge': 'Cal State Northridge', 'CSUN': 'Cal State Northridge',
    'Mount St. Mary\'s': 'Mount St. Mary\'s', 'Saint Joseph\'s': 'St. Joseph\'s', 'Saint Peter\'s': 'St. Peter\'s',
    'St. John\'s': 'St. John\'s (NY)', 'Saint John\'s': 'St. John\'s (NY)', 'Loyola Chicago': 'Loyola (IL)',
    'Loyola MD': 'Loyola (MD)', 'Loyola Maryland': 'Loyola (MD)', 'Miami FL': 'Miami (FL)', 'Miami OH': 'Miami (OH)',
    'Albany': 'Albany (NY)', 'Queens': 'Queens (NC)', 'Nebraska Omaha': 'Omaha', 'UMKC': 'Kansas City',
    'Fairleigh Dickinson': 'FDU', 'Detroit': 'Detroit Mercy', 'Illinois Chicago': 'UIC',
    'Maryland Eastern Shore': 'Maryland-Eastern Shore', 'Bethune Cookman': 'Bethune-Cookman',
    'Gardner Webb': 'Gardner-Webb', 'Prairie View A&M': 'Prairie View', 'Grambling St.': 'Grambling',
    'Grambling State': 'Grambling', 'Nicholls St.': 'Nicholls State', 'McNeese St.': 'McNeese State',
    'McNeese': 'McNeese State', 'Nicholls': 'Nicholls State', 'Sam Houston St.': 'Sam Houston',
    'Sam Houston State': 'Sam Houston', 'Texas A&M Commerce': 'East Texas A&M', 'Southeastern Louisiana': 'Southeastern Louisiana',
    'UC Davis': 'UC-Davis', 'UC Irvine': 'UC-Irvine', 'UC Riverside': 'UC-Riverside', 'UC San Diego': 'UC-San Diego',
    'UC Santa Barbara': 'UCSB', 'Seattle U': 'Seattle', 'Central Connecticut St.': 'Central Connecticut',
    'Central Connecticut State': 'Central Connecticut', 'IU Indy': 'IU Indianapolis', 'IUPUI': 'IU Indianapolis',
    'Purdue Fort Wayne': 'Purdue Fort Wayne', 'Fort Wayne': 'Purdue Fort Wayne', 'St. Thomas MN': 'St. Thomas',
    'St. Thomas (MN)': 'St. Thomas', 'Florida International': 'Florida International', 'FIU': 'Florida International',
    'East Tennessee St.': 'ETSU', 'East Tennessee State': 'ETSU', 'N.C. State': 'NC State', 'North Carolina St.': 'NC State',
    'North Carolina State': 'NC State', 'Southern Miss': 'Southern Miss', 'Southern Mississippi': 'Southern Miss',
    'Long Island': 'LIU', 'LIU Brooklyn': 'LIU', 'Long Island University': 'LIU', 'UTSA': 'UTSA',
    'Texas San Antonio': 'UTSA', 'UT San Antonio': 'UTSA', 'UT Arlington': 'UT Arlington', 'Texas Arlington': 'UT Arlington',
    'Little Rock': 'Little Rock', 'Arkansas Little Rock': 'Little Rock', 'UALR': 'Little Rock',
    'Louisiana Lafayette': 'Louisiana', 'UL Lafayette': 'Louisiana', 'Mississippi Valley St.': 'Mississippi Valley State',
    'USC Upstate': 'USC Upstate', 'South Carolina Upstate': 'USC Upstate', 'Kennesaw St.': 'Kennesaw State',
    'Citadel': 'The Citadel', 'William and Mary': 'William & Mary', 'College of Charleston': 'College of Charleston',
    'Charleston': 'College of Charleston', 'Hawai\'i': 'Hawaii', 'San José State': 'San Jose State',
    'San Jose St.': 'San Jose State', 'Penn': 'Penn', 'Pennsylvania': 'Penn', 'Saint Francis': 'Saint Francis (PA)',
    'Boston U': 'Boston University', 'Boston Univ.': 'Boston University', 'App State': 'Appalachian State',
    'Appalachian St.': 'Appalachian State', 'UNC Asheville': 'UNC Asheville', 'NC Asheville': 'UNC Asheville',
    'NC Greensboro': 'UNC Greensboro', 'NC Wilmington': 'UNC Wilmington', 'UNCW': 'UNC Wilmington',
    'Stephen F Austin': 'Stephen F. Austin', 'SFA': 'Stephen F. Austin', 'Texas A&M-CC': 'Texas A&M-Corpus Christi',
    'Utah Tech': 'Utah Tech', 'Dixie St.': 'Utah Tech', 'Green Bay': 'Green Bay', 'Wisconsin Green Bay': 'Green Bay',
    'Milwaukee': 'Milwaukee', 'Wisconsin Milwaukee': 'Milwaukee', 'Southern Utah': 'Southern Utah',
    'Southern Univ.': 'Southern', 'Southern U.': 'Southern', 'Alabama A&M': 'Alabama A&M',
    # The Odds API / Kalshi / CollegeBasketballData
    'UConn': 'UConn', 'Ole Miss': 'Ole Miss', 'Miami': 'Miami (FL)', 'Miami (Ohio)': 'Miami (OH)',
    'Saint Mary\'s (CA)': 'Saint Mary\'s', 'St. Mary\'s': 'Saint Mary\'s', 'Hawaii Rainbow Warriors': 'Hawaii',
    'UT Martin': 'UT-Martin', 'Tennessee-Martin': 'UT-Martin', 'UTRGV': 'Texas-Rio Grande Valley',
    'Texas Rio Grande Valley': 'Texas-Rio Grande Valley', 'Cal Baptist': 'California Baptist',
    'Omaha Mavericks': 'Omaha', 'Kansas City Roos': 'Kansas City', 'SE Missouri St': 'Southeast Missouri State',
    'SE Louisiana': 'Southeastern Louisiana', 'Southeastern Louisiana Lions': 'Southeastern Louisiana',
    'UMass Lowell River Hawks': 'UMass-Lowell', 'Louisiana-Lafayette': 'Louisiana', 'UL Monroe': 'Louisiana-Monroe',
    'Grambling St Tigers': 'Grambling', 'Florida Intl': 'Florida International', 'Fla. International': 'Florida International',
    'Texas A&M-Commerce': 'East Texas A&M', 'Queens University': 'Queens (NC)', 'St Thomas (MN)': 'St. Thomas',
    'Saint Thomas': 'St. Thomas', 'Purdue-Fort Wayne': 'Purdue Fort Wayne', 'Detroit Mercy Titans': 'Detroit Mercy',
    'Albany Great Danes': 'Albany (NY)', 'UAlbany': 'Albany (NY)', 'Loyola (Chi)': 'Loyola (IL)',
    'Loyola-Chicago': 'Loyola (IL)', 'Loyola (Md)': 'Loyola (MD)', 'Loyola-Maryland': 'Loyola (MD)',
    'Mount St Mary\'s': 'Mount St. Mary\'s', 'St. Francis (PA)': 'Saint Francis (PA)', 'St Francis (PA)': 'Saint Francis (PA)',
    'Arkansas-Little Rock': 'Little Rock', 'Texas-Arlington': 'UT Arlington', 'Texas-San Antonio': 'UTSA',
    'UTEP Miners': 'UTEP', 'Texas-El Paso': 'UTEP', 'UC Santa Barbara Gauchos': 'UCSB', 'Gardner-Webb Runnin Bulldogs': 'Gardner-Webb',
    'Pitt Panthers': 'Pitt', 'NC State Wolfpack': 'NC State', 'North Carolina Tar Heels': 'UNC',
    'East Texas A&M Lions': 'East Texas A&M', 'IUPUI Jaguars': 'IU Indianapolis', 'IU Indianapolis Jaguars': 'IU Indianapolis',
    'Southern Indiana Screaming Eagles': 'Southern Indiana', 'SIU Edwardsville Cougars': 'SIU-Edwardsville',
    'Seattle Redhawks': 'Seattle', 'Saint Joseph\'s Hawks': 'St. Joseph\'s', 'Saint Peter\'s Peacocks': 'St. Peter\'s',
    'St. John\'s Red Storm': 'St. John\'s (NY)', 'Prairie View A&M Panthers': 'Prairie View',
    'Sam Houston Bearkats': 'Sam Houston', 'Sam Houston State Bearkats': 'Sam Houston', 'McNeese Cowboys': 'McNeese State',
    'Nicholls Colonels': 'Nicholls State', 'Nicholls State Colonels': 'Nicholls State', 'Le Moyne Dolphins': 'Le Moyne',
    'Mercyhurst Lakers': 'Mercyhurst', 'West Georgia Wolves': 'West Georgia', 'New Haven Chargers': 'New Haven',
    'Charleston Cougars': 'College of Charleston', 'St. Thomas-Minnesota': 'St. Thomas',
    'University at Albany': 'Albany (NY)',
    'Grand Canyon Antelopes': 'Grand Canyon', 'CSU Fullerton': 'Cal State Fullerton', 'CSU Bakersfield': 'Cal State Bakersfield',
    'CSU Northridge': 'Cal State Northridge', 'GW': 'George Washington', 'GW Revolutionaries': 'George Washington', 'Queens University Royals': 'Queens (NC)', 'Queens Royals': 'Queens (NC)', 'Kansas City': 'Kansas City', 'Missouri-Kansas City': 'Kansas City',
}

_VARIANTS = (
    (re.compile(r'\bst\.?$', re.I), 'State'),            # "Kennesaw St." -> "Kennesaw State"
    (re.compile(r'\bst\.?(?=\s)', re.I), 'State'),        # "Cal St. Fullerton" -> "Cal State Fullerton"
    (re.compile(r'^saint\b', re.I), 'St.'),               # "Saint Bonaventure" -> "St. Bonaventure"
    (re.compile(r'^st\.?\s', re.I), 'Saint '),            # "St. Louis" -> "Saint Louis"
    (re.compile(r'\s+university$', re.I), ''),            # "Lamar University" -> "Lamar"
    (re.compile(r'^university of\s+', re.I), ''),         # "University of Idaho" -> "Idaho"
)  # Never strip a parenthesized campus: "Miami (OH)" must not become Miami (FL).


class TeamIndex:
    """Resolve outside names (and ESPN team ids) to canonical names; see the module docstring."""

    def __init__(self, known, mappings=(), catalog=(), extra=None):
        self.known = {name_key(name): name for name in known if name}
        rows = list(mappings) + [dict(source_name=a, canonical_name=b) for a, b in {**SOURCE_ALIASES, **(extra or {})}.items()]
        self.aliases = alias_index(rows)
        self.by_espn_id = {}
        self.catalog = {}
        self.nicknames = set()
        for team in catalog:
            canonical = self._direct(team.get('name'))
            if not canonical:
                continue
            if team.get('id'):
                self.by_espn_id[str(team['id'])] = canonical
            if team.get('nickname'):
                self.nicknames.add(' '.join(team['nickname'].split()).casefold())
            for label in (team.get('name'), f"{team.get('name')} {team.get('nickname') or ''}".strip()):
                key = name_key(label)
                if key:
                    self.catalog.setdefault(key, set()).add(canonical)
        self.unmatched = Counter()

    def _candidates(self, key):
        found = set()
        for alias in {key, *self.aliases.get(key, set())}:
            if alias in self.known:
                found.add(self.known[alias])
        return found

    def _direct(self, name):
        found = self._candidates(name_key(name))
        return next(iter(found)) if len(found) == 1 else None

    def _school(self, name):
        """The school part of "School Nickname" ("Wichita St Shockers" -> "Wichita St") for every ESPN nickname the
        name ends with (longest first), as candidate spellings."""
        words = name.split()
        out = []
        for size in (3, 2, 1):
            if len(words) > size and ' '.join(words[-size:]).casefold() in self.nicknames:
                out.append(' '.join(words[:-size]))
        return out

    def _lookup(self, name):
        """Candidates for one spelling: direct and alias matches, the catalog, then spelling variants."""
        key = name_key(name)
        for found in (self._candidates(key), self.catalog.get(key, set())):
            if found:
                return found
        variants = set()
        for pattern, replacement in _VARIANTS:
            changed = pattern.sub(replacement, name.strip()).strip()
            if changed and changed != name.strip():
                variants |= self._candidates(name_key(changed)) | self.catalog.get(name_key(changed), set())
        return variants

    def resolve(self, name, espn_id=None):
        """The canonical team for ``name`` (or ESPN team id ``espn_id``), or None if unknown or ambiguous."""
        if espn_id is not None and str(espn_id) in self.by_espn_id:
            return self.by_espn_id[str(espn_id)]
        if not name:
            return None
        found = self._lookup(name)
        if not found:
            # "Grand Canyon Antelopes": drop a trailing ESPN nickname and look the school up.
            for school in self._school(name):
                found = self._lookup(school)
                if found:
                    break
        if len(found) == 1:
            return next(iter(found))
        self.unmatched[name] += 1
        return None


def load_team_index(connection, season, extra=None):
    """``TeamIndex`` over this season's Division I teams (``conferences``), recorded aliases and ESPN's catalog."""
    from scraper.game_broadcasts_scraper import ESPN_TEAM_ALIASES
    from utility.team_colors import catalog
    with connection.cursor() as cursor:
        cursor.execute("SELECT team FROM conferences WHERE season = %s AND conference <> 'Not D1'", (season,))
        known = [row[0] for row in cursor.fetchall()]
        cursor.execute("SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type = 'team'")
        mappings = [dict(source_name=a, canonical_name=b) for a, b in cursor.fetchall()]
    mappings += [dict(source_name=a, canonical_name=b) for a, b in ESPN_TEAM_ALIASES.items()]
    try:
        teams = catalog()
    except (OSError, ValueError, KeyError):
        teams = []
    return TeamIndex(known, mappings, teams, extra)
