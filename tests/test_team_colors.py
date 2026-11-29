import unittest

from utility.team_colors import match

TEAMS = [dict(id='150', name='Duke', primary='#00539b', secondary='#ffffff'),
         dict(id='41', name='UConn', primary='#000e2f', secondary='#e4002b'),
         dict(id='44', name='American University', primary='#c4122e', secondary='#00205b'),
         dict(id='2390', name='Miami', primary='#f47321', secondary='#005030')]


class MatchTest(unittest.TestCase):
    def test_matches_exact_names_mapped_aliases_and_extra_spellings(self):
        mappings = [dict(source_name='Connecticut', canonical_name='UConn')]
        found = match(['Duke', 'Connecticut', 'American', 'Miami (FL)', 'Le Moyne'], mappings, TEAMS)
        self.assertEqual(found['Duke'], dict(primary='#00539b', secondary='#ffffff', espn_id='150'))
        self.assertEqual(found['Connecticut']['espn_id'], '41')
        self.assertEqual(found['American']['espn_id'], '44')
        self.assertEqual(found['Miami (FL)']['espn_id'], '2390')
        self.assertNotIn('Le Moyne', found)


if __name__ == '__main__':
    unittest.main()
