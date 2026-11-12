"""Committee-informed watchlist. Weights are editorial, not an NCAA formula."""


def build_watchlist(net, kenpom, winners, season):
    size, auto_slots = (76, 32) if int(season[:4]) >= 2026 else (68, 31)
    kp = {r['team']: r for r in kenpom}
    teams = {}
    order = lambda r: r.get('selection_rank') or r.get('net_rank') or 9999
    for row in sorted(net, key=order):
        if row.get('conference') != 'Not D1':
            teams.setdefault(row['team'], dict(row))
    for name, row in kp.items():
        if row.get('conference') != 'Not D1':
            teams.setdefault(name, {'team': name, 'conference': row.get('conference'), 'logo_url': row.get('logo_url')})
    for name, row in teams.items():
        row['kenpom_rank'] = kp.get(name, {}).get('kenpom_rank')
        n = lambda key: row.get(key) or 0
        # NET anchors the resume; quality wins, bad losses and road results
        # complement it. KenPom contributes predictive evidence, when available.
        if row.get('ranking_source') == 'composite':
            # Already blended: KenPom and the AP poll lead, with the NET and
            # Quadrant results folded in once published. Share the bracket's
            # lower-is-better selection rank so both views agree.
            row['selection_score'] = row.get('selection_rank', row.get('net_rank'))
        elif row.get('net_rank'):
            base = 0.8 * row['net_rank'] + 0.2 * (row['kenpom_rank'] or row['net_rank'])
            row['selection_score'] = round(base - 3*n('quad1_wins') - n('quad2_wins')
                + 3*n('quad3_losses') + 6*n('quad4_losses') - 0.5*n('road_wins'), 2)
        else:
            row['selection_score'] = None
    ranked = sorted((r for r in teams.values() if r['selection_score'] is not None), key=lambda r: (r['selection_score'], order(r), r['team']))
    automatic = {}
    for row in ranked:
        if row.get('conference'):
            automatic.setdefault(row['conference'], row['team'])
    for conference, name in winners.items():
        if name in teams:
            automatic[conference] = name
    auto_names = set(automatic.values())
    at_large = [r for r in ranked if r['team'] not in auto_names]
    slots = size - auto_slots
    selected = {r['team'] for r in at_large[:slots]}
    last_in = {r['team'] for r in at_large[max(0, slots-4):slots]}
    out = {r['team'] for r in at_large[slots:slots+8]}
    result = []
    for row in sorted(teams.values(), key=lambda r: (r['selection_score'] is None, r['selection_score'] or 0, r['kenpom_rank'] or 999)):
        name = row['team']
        status = None
        if name in auto_names:
            status = 'Automatic bid' if winners.get(row['conference']) == name else 'Auto-bid contender'
        elif name in last_in:
            status = 'Last four in'
        elif name in selected:
            status = 'Projected at-large'
        elif name in out:
            status = 'First four out' if name in {r['team'] for r in at_large[slots:slots+4]} else 'Next four out'
        elif row['kenpom_rank'] and row['kenpom_rank'] <= 100:
            status = 'KenPom watch'
        if status:
            row['status'] = status
            row['in_field'] = name in auto_names or name in selected
            result.append(row)
    return {'rows': result, 'field_size': size, 'automatic_slots': auto_slots, 'at_large_slots': slots,
            'projected_count': sum(r['in_field'] for r in result), 'conference_count': len(automatic),
            'has_net': bool(net), 'has_kenpom': bool(kenpom)}
