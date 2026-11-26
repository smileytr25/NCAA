import os
from dotenv import load_dotenv
from utility.db import get_db_connection


NET_TEAM_MAPPINGS = {
    "North Carolina": "UNC", "Southern California": "USC", "McNeese": "McNeese State",
    "South Fla.": "South Florida",
    "Seattle U": "Seattle", "UNI": "Northern Iowa", "Pittsburgh": "Pitt",
    "Middle Tenn.": "Middle Tennessee", "Saint Mary's (CA)": "Saint Mary's",
    "UC San Diego": "UC-San Diego", "SFA": "Stephen F. Austin", "LMU (CA)": "Loyola Marymount",
    "UNCW": "UNC Wilmington", "UC Irvine": "UC-Irvine", "UC Davis": "UC-Davis",
    "St. Thomas (MN)": "St. Thomas", "Southern Ill.": "Southern Illinois",
    "Northern Colo.": "Northern Colorado", "UC Santa Barbara": "UCSB",
    "Southern Miss.": "Southern Miss", "UT Martin": "UT-Martin",
    "Col. of Charleston": "College of Charleston", "Massachusetts": "UMass",
    "FIU": "Florida International", "UTRGV": "Texas-Rio Grande Valley",
    "UIW": "Incarnate Word", "Charleston So.": "Charleston Southern",
    "Nicholls": "Nicholls State", "A&M-Corpus Christi": "Texas A&M-Corpus Christi",
    "FGCU": "Florida Gulf Coast", "Southeast Mo. State": "Southeast Missouri State",
    "CSUN": "Cal State Northridge", "Central Ark.": "Central Arkansas",
    "App State": "Appalachian State", "Central Conn. State": "Central Connecticut",
    "Lamar University": "Lamar", "Saint Joseph's": "St. Joseph's",
    "UC Riverside": "UC-Riverside", "SIUE": "SIU-Edwardsville",
    "Northern Ariz.": "Northern Arizona", "Boston U.": "Boston University",
    "Eastern Wash.": "Eastern Washington", "N.C. A&T": "North Carolina A&T",
    "Saint Peter's": "St. Peter's", "Western Caro.": "Western Carolina",
    "Southeastern La.": "Southeastern Louisiana", "Army West Point": "Army",
    "Southern U.": "Southern", "Ark.-Pine Bluff": "Arkansas-Pine Bluff",
    "North Ala.": "North Alabama", "CSU Bakersfield": "Cal State Bakersfield",
    "Eastern Ill.": "Eastern Illinois", "Loyola Chicago": "Loyola (IL)",
    "Alcorn": "Alcorn State", "Mount State Mary's": "Mount St. Mary's",
    "NIU": "Northern Illinois", "UAlbany": "Albany (NY)", "UMass Lowell": "UMass-Lowell",
    "IU Indy": "IU Indianapolis", "UMES": "Maryland-Eastern Shore",
    "Southern Ind.": "Southern Indiana", "Western Ill.": "Western Illinois",
    "Loyola Maryland": "Loyola (MD)", "N.C. Central": "North Carolina Central",
    "ULM": "Louisiana-Monroe", "Saint Francis": "Saint Francis (PA)",
    "Mississippi Val.": "Mississippi Valley State",
}

# Sports Reference school-index names (used by the roster import) that differ
# from the names the rest of the site uses.
SPORTS_REFERENCE_TEAM_MAPPINGS = {
    "Brigham Young": "BYU", "Central Connecticut State": "Central Connecticut",
    "Illinois–Chicago": "UIC", "Long Island University": "LIU", "Louisiana State": "LSU",
    "Massachusetts–Lowell": "UMass-Lowell", "Nevada–Las Vegas": "UNLV", "Pennsylvania": "Penn",
    "South Carolina Upstate": "USC Upstate", "Southern Methodist": "SMU",
    "Southern Mississippi": "Southern Miss", "TAMUCC": "Texas A&M-Corpus Christi",
    "Tennessee–Martin": "UT-Martin", "Texas Christian": "TCU", "Virginia Commonwealth": "VCU",
}

LOGO_TEAM_MAPPINGS = {
    "SIU Edwardsville": "SIU-Edwardsville",
    "Sacremento State": "Sacramento State",
    **NET_TEAM_MAPPINGS,
    "Iowa St.": "Iowa State",
    "IU Indy": "IU Indianapolis",
    "Loyola Maryland": "Loyola (MD)",
    "CSU Bakersfield": "Cal State Bakersfield",
    "Charleston So.": "Charleston Southern",
    "CSUN": "Cal State Northridge",
    "UNI": "Northern Iowa",
    "A&M-Corpus Christi": "Texas A&M-Corpus Christi",
    "Southern Miss.": "Southern Miss",
    "Saint Francis": "Saint Francis (PA)",
    "Loyola (IL)": "Loyola Chicago",
    "Ark.-Pine Bluff": "Arkansas-Pine Bluff",
    "UC-Riverside": "UC Riverside",
    "UC Riverside": "UC Riverside",
    "McNeese State": "McNeese",
    "McNeese": "McNeese",
    "McNeese St.": "McNeese",
    "UC-Davis": "UC Davis",
    "UC Davis": "UC Davis",
    "UC-Irvine": "UC Irvine",
    "UC Irvine": "UC Irvine",
    "UC-San Diego": "UC San Diego",
    "UC San Diego": "UC San Diego",
    "Southeast Mo. State": "Southeast Missouri State",
    "Prairie View": "Prairie View A&M",
    "St. Joseph's": "Saint Joseph's",
    "St. Peter's": "Saint Peter's",
    "UCSB": "UC Santa Barbara",
    "St. Thomas": "St. Thomas",
    "LSU New Orleans": "New Orleans",
    "Central Conn. State": "Central Connecticut",
    "Central Conn. St.": "Central Connecticut",
    "Southeast Mo. St.": "Southeast Missouri State",
}

KENPOM_CONFERENCE_MAPPINGS = {
    "A10": "Atlantic 10", "AE": "America East", "ASun": "ASUN", "Amer": "American",
    "B10": "Big Ten", "B12": "Big 12", "BE": "Big East", "BSky": "Big Sky",
    "BSth": "Big South", "BW": "Big West", "Horz": "Horizon", "Ivy": "Ivy League",
    "MWC": "Mountain West", "PL": "Patriot", "SB": "Sun Belt", "SC": "SoCon",
    "Slnd": "Southland", "Sum": "Summit League",
}

AP_TEAM_MAPPINGS = {
    "Connecticut": "UConn",
    "North Carolina": "UNC",
    "St. John's": "St. John's (NY)",
}

KENPOM_TEAM_MAPPINGS = {
    "Southeast Missouri": "Southeast Missouri State",
    "Connecticut": "UConn", "St. John's": "St. John's (NY)", "North Carolina": "UNC",
    "Miami FL": "Miami (FL)", "Miami OH": "Miami (OH)", "N.C. State": "NC State",
    "Mississippi": "Ole Miss", "Pittsburgh": "Pitt", "Sam Houston State": "Sam Houston",
    "UC Irvine": "UC-Irvine", "Illinois Chicago": "UIC", "UC San Diego": "UC-San Diego",
    "UT Rio Grande Valley": "Texas-Rio Grande Valley", "UC Santa Barbara": "UCSB",
    "Cal Baptist": "California Baptist", "Saint Joseph's": "St. Joseph's",
    "East Tennessee State": "ETSU", "UC Davis": "UC-Davis", "Queens": "Queens (NC)",
    "Massachusetts": "UMass", "Charleston": "College of Charleston",
    "Texas A&M Corpus Chris": "Texas A&M-Corpus Christi", "FIU": "Florida International",
    "Tennessee Martin": "UT-Martin", "Bethune Cookman": "Bethune-Cookman",
    "Saint Peter's": "St. Peter's", "SIU Edwardsville": "SIU-Edwardsville",
    "UC Riverside": "UC-Riverside", "Nebraska Omaha": "Omaha",
    "Mount State Mary's": "Mount St. Mary's", "Grambling State": "Grambling",
    "Loyola Chicago": "Loyola (IL)", "IU Indy": "IU Indianapolis",
    "Prairie View A&M": "Prairie View", "Loyola MD": "Loyola (MD)",
    "Albany": "Albany (NY)", "Arkansas Pine Bluff": "Arkansas-Pine Bluff",
    "UMass Lowell": "UMass-Lowell", "Fairleigh Dickinson": "FDU",
    "Maryland Eastern Shore": "Maryland-Eastern Shore", "Louisiana Monroe": "Louisiana-Monroe",
    "Saint Francis": "Saint Francis (PA)",
    "Gardner Webb": "Gardner-Webb",
}


def mapping_rows():
    rows = []
    rows.extend(("team", "net", source, canonical) for source, canonical in NET_TEAM_MAPPINGS.items())
    rows.extend(("team", "logo", source, canonical) for source, canonical in LOGO_TEAM_MAPPINGS.items())
    rows.extend(("team", "kenpom", source, canonical) for source, canonical in KENPOM_TEAM_MAPPINGS.items())
    rows.extend(("team", "ap", source, canonical) for source, canonical in AP_TEAM_MAPPINGS.items())
    rows.extend(("team", "sports-reference", source, canonical) for source, canonical in SPORTS_REFERENCE_TEAM_MAPPINGS.items())
    rows.extend(("conference", "kenpom", source, canonical) for source, canonical in KENPOM_CONFERENCE_MAPPINGS.items())
    return rows


def main():
    load_dotenv()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.executemany("""
                INSERT INTO name_mappings (mapping_type, source, source_name, canonical_name)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (mapping_type, source, source_name) DO UPDATE SET
                    canonical_name = EXCLUDED.canonical_name,
                    updated_at = CURRENT_TIMESTAMP
            """, mapping_rows())
        conn.commit()
    finally:
        conn.close()

    print(f"Upserted {len(mapping_rows())} name mappings")


if __name__ == "__main__":
    main()
