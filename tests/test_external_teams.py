"""Outside sources' team names resolve to exactly one of ours, or to nothing."""
import unittest

from utility.external_teams import TeamIndex

KNOWN = ['UConn', 'UNC', 'NC State', 'Miami (FL)', 'Miami (OH)', 'Wichita State', 'Southeast Missouri State',
         'Saint Mary\'s', 'St. John\'s (NY)', 'Saint Louis', 'St. Bonaventure', 'American', 'Kennesaw State',
         'Cal State Fullerton', 'Texas A&M', 'Texas A&M-Corpus Christi', 'Lamar', 'Grand Canyon', 'USC', 'USC Upstate',
         'Loyola (IL)', 'Loyola (MD)', 'Loyola Marymount', 'Prairie View', 'George Washington']
CATALOG = [dict(id='41', name='UConn', nickname='Huskies'), dict(id='153', name='North Carolina', nickname='Tar Heels'),
           dict(id='2390', name='Miami', nickname='Hurricanes'), dict(id='193', name='Miami (OH)', nickname='RedHawks'),
           dict(id='2724', name='Wichita State', nickname='Shockers'),
           dict(id='2546', name='Southeast Missouri State', nickname='Redhawks'),
           dict(id='2608', name="Saint Mary's", nickname='Gaels'), dict(id='2', name='American University', nickname='Eagles'),
           dict(id='2504', name='Prairie View A&M', nickname='Panthers'), dict(id='2908', name='USC Upstate', nickname='Spartans'), dict(id='45', name='George Washington', nickname='Revolutionaries')]
MAPPINGS = [dict(source_name='North Carolina', canonical_name='UNC'), dict(source_name='Miami', canonical_name='Miami (FL)'),
            dict(source_name='American University', canonical_name='American'),
            dict(source_name='Prairie View A&M', canonical_name='Prairie View')]


class TeamIndexTests(unittest.TestCase):
    def setUp(self):
        self.index = TeamIndex(KNOWN, MAPPINGS, CATALOG)

    def test_exact_names_and_recorded_aliases(self):
        self.assertEqual(self.index.resolve('UConn'), 'UConn')
        self.assertEqual(self.index.resolve('Connecticut'), 'UConn')  # SOURCE_ALIASES
        self.assertEqual(self.index.resolve('North Carolina'), 'UNC')
        self.assertEqual(self.index.resolve('N.C. State'), 'NC State')

    def test_espn_catalog_full_names_and_ids(self):
        self.assertEqual(self.index.resolve('North Carolina Tar Heels'), 'UNC')
        self.assertEqual(self.index.resolve('Miami Hurricanes'), 'Miami (FL)')
        self.assertEqual(self.index.resolve('Miami (OH) RedHawks'), 'Miami (OH)')
        self.assertEqual(self.index.resolve(None, espn_id='41'), 'UConn')
        self.assertEqual(self.index.resolve('anything', espn_id='2724'), 'Wichita State')

    def test_spelling_variants_and_trailing_nicknames(self):
        self.assertEqual(self.index.resolve('Kennesaw St.'), 'Kennesaw State')
        self.assertEqual(self.index.resolve('Cal St. Fullerton'), 'Cal State Fullerton')
        self.assertEqual(self.index.resolve('St. Louis'), 'Saint Louis')
        self.assertEqual(self.index.resolve('Saint Bonaventure'), 'St. Bonaventure')
        self.assertEqual(self.index.resolve('Lamar University'), 'Lamar')
        self.assertEqual(self.index.resolve('Wichita St Shockers'), 'Wichita State')
        self.assertEqual(self.index.resolve('SE Missouri St Redhawks'), 'Southeast Missouri State')
        self.assertEqual(self.index.resolve('American Eagles'), 'American')
        self.assertEqual(self.index.resolve('Prairie View Panthers'), 'Prairie View')
        self.assertEqual(self.index.resolve('GW Revolutionaries'), 'George Washington')
        self.assertEqual(self.index.resolve('Grand Canyon Antelopes'), 'Grand Canyon')

    def test_campuses_are_never_collapsed(self):
        self.assertEqual(self.index.resolve('Miami (OH)'), 'Miami (OH)')
        self.assertEqual(self.index.resolve('Miami OH'), 'Miami (OH)')
        self.assertEqual(self.index.resolve('Loyola Chicago'), 'Loyola (IL)')
        self.assertEqual(self.index.resolve('Loyola Maryland'), 'Loyola (MD)')
        self.assertEqual(self.index.resolve('USC Upstate Spartans'), 'USC Upstate')
        self.assertIsNone(self.index.resolve('Loyola'))  # Three Loyolas: never guess.
        self.assertEqual(self.index.resolve('Texas A&M CC'), 'Texas A&M-Corpus Christi')  # Never plain Texas A&M.

    def test_unknown_schools_are_counted_not_guessed(self):
        self.assertIsNone(self.index.resolve('Bob Jones'))
        self.assertIsNone(self.index.resolve(''))
        self.assertEqual(self.index.unmatched['Bob Jones'], 1)

    def test_ambiguous_aliases_resolve_to_nothing(self):
        index = TeamIndex(['Alpha', 'Beta'], [dict(source_name='AB', canonical_name='Alpha'), dict(source_name='AB', canonical_name='Beta')])
        self.assertIsNone(index.resolve('AB'))


if __name__ == '__main__':
    unittest.main()
