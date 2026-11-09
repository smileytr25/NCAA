import assert from 'node:assert/strict';
import { test } from 'node:test';
import { searchLabTeams } from '../src/lib/marchTeams.js';

test('default stays curated while search includes favorites and teams without rankings', () => {
    const sleeper = { team: 'VCU', conference: 'Atlantic 10' };
    const data = { radar: [sleeper], teams: [
        { team: 'Duke', conference: 'ACC' }, sleeper,
        { team: 'SIU Edwardsville', conference: 'OVC' },
        { team: 'Unrated School', conference: 'OVC' },
    ] };
    assert.deepEqual(searchLabTeams(data, '  '), [sleeper]);
    assert.equal(searchLabTeams(data, 'DUKE')[0].team, 'Duke');
    assert.equal(searchLabTeams(data, 'siu-edwardsville')[0].team, 'SIU Edwardsville');
    assert.equal(searchLabTeams(data, 'unrated')[0].team, 'Unrated School');
    assert.equal(searchLabTeams(data, 'OVC').length, 2);
    assert.deepEqual(searchLabTeams(data, 'no match'), []);
});
