// Hand-built looks, A–B. Each entry: story (why this look), motion, parts.
// Parts carry a `label` shown in the wardrobe panel. No logos are reproduced;
// nicknames that name Native peoples or religious figures get fan gear only.
export default {
    "2000": { // Abilene Christian Wildcats
        story: "Willie the Wildcat in purple, with a nod to Abilene's frontier cattle-trail history",
        motion: "hop",
        parts: [
            { kind: "ears", style: "cougar", color: "p", inner: "s", label: "Wildcat ears" },
            { kind: "muzzle", style: "cat", color: "s" }, { kind: "whiskers" },
            { kind: "tail", style: "cat", color: "p" },
            { kind: "bandana_neck", color: "p", paisley: false, label: "Purple trail bandana" },
            { kind: "lasso", label: "Lariat (Abilene began as a cattle-shipping town)" },
        ],
    },
    "2005": { // Air Force Falcons
        story: "The Academy keeps live falcons and its cadets fly them at games; Pivot wears the flight cap and wings",
        motion: "flap",
        parts: [
            { kind: "crest", style: "hawk", color: "#6b5a4a", color2: "#3d2f24", label: "Falcon crown" },
            { kind: "beak", style: "hooked", color: "#e8b64a", cere: "yellow", size: 0.85 },
            { kind: "wings", color: "#5a4a3a", color2: "#c8b8a0", label: "Falcon wings" },
            { kind: "aviator", color: "#3a2a1a", lens: "#7fc7e8", label: "Flight helmet & goggles" },
            { kind: "pin", icon: "star", color: "p", iconColor: "silver", label: "Silver star pin" },
        ],
    },
    "2006": { // Akron Zips
        story: "Akron was the Rubber Capital of the World; ‘Zips’ comes from the Zipper rubber overshoe. Zippy is a kangaroo",
        motion: "bounce_tall",
        parts: [
            { kind: "ears", style: "kangaroo", color: "#b07a3e", inner: "#e8c8a0", label: "Kangaroo ears" },
            { kind: "muzzle", style: "kangaroo", color: "#e8c8a0" },
            { kind: "tail", style: "kangaroo", color: "#b07a3e" },
            { kind: "rubber_tire", label: "Tire (Rubber City)" },
            { kind: "sneakers", color: "p", stripe: "s", label: "Rubber ‘Zippers’" },
        ],
    },
    "333": { // Alabama Crimson Tide
        story: "Bear Bryant's houndstooth hat and Big Al the elephant's crimson",
        motion: "march",
        parts: [
            { kind: "houndstooth", color: "black", band: "p", label: "Houndstooth fedora" },
            { kind: "sweater", color: "p", trim: "white", chevron: true, label: "Crimson letter sweater" },
            { kind: "flag", color: "p", color2: "white", stripes: 2, raise: 30, label: "Crimson-and-white flag" },
        ],
    },
    "2010": { // Alabama A&M Bulldogs
        story: "Maroon-and-white Bulldogs from Huntsville, the Rocket City",
        motion: "hop",
        parts: [
            { kind: "ears", style: "bulldog", color: "white", inner: "pink" },
            { kind: "muzzle", style: "bulldog", color: "white" },
            { kind: "collar", color: "p", spikes: true, label: "Spiked bulldog collar" },
            { kind: "rocket", color: "white", accent: "p", label: "Rocket (Huntsville, ‘Rocket City’)" },
        ],
    },
    "2011": { // Alabama State Hornets
        story: "The Mighty Marching Hornets band, in black and gold",
        motion: "march",
        parts: [
            { kind: "antennae", color: "black", tip: "p", label: "Hornet antennae" },
            { kind: "wings", style: "insect", label: "Hornet wings" },
            { kind: "stinger" },
            { kind: "coat", color: "black", trim: "p", crossbelts: "p", braid: "gold", label: "Marching band coat" },
            { kind: "trumpet", label: "Trumpet" },
        ],
    },
    "2016": { // Alcorn State Braves
        story: "Alcorn's band, the Sounds of Dyn-O-Mite, in purple and gold (fan gear only for this nickname)",
        colors: { p: "#46166a", s: "#e8b64a" },
        motion: "march",
        parts: [
            { kind: "shako", color: "p", plume: "s", trim: "gold", label: "Band shako" },
            { kind: "coat", color: "p", trim: "s", crossbelts: "s", label: "Band coat" },
            { kind: "trombone", label: "Trombone" },
            { kind: "pin", icon: "magnolia", color: "p", label: "Magnolia State pin" },
        ],
    },
    "44": { // American University Eagles
        story: "Clawed Eagle in red and blue, a few miles from the U.S. Capitol",
        motion: "flap",
        parts: [
            { kind: "crest", style: "eagle", color: "white", depth: 0.34, label: "Bald eagle hood" },
            { kind: "beak", style: "hooked", color: "gold" },
            { kind: "wings", color: "#5a3a22", color2: "#3d2716" },
            { kind: "necktie", color: "p", color2: "navy", stripes: true, label: "Striped Washington tie" },
            { kind: "pin", icon: "capitol", color: "navy", iconColor: "white", label: "Capitol dome pin" },
        ],
    },
    "2026": { // App State Mountaineers
        story: "Yosef the Mountaineer of the Blue Ridge, black and gold",
        motion: "march",
        parts: [
            { kind: "campaign", color: "#5a3a22", band: "s", label: "Mountain hat" },
            { kind: "beard", color: "#6b4226", label: "Yosef's beard" },
            { kind: "overalls", color: "denim", label: "Overalls" },
            { kind: "banjo", label: "Banjo (Appalachian string music)" },
        ],
    },
    "12": { // Arizona Wildcats
        story: "Wilber the Wildcat; ‘Bear Down’ is the Wildcats' motto; Sonoran Desert pin",
        motion: "hop",
        parts: [
            { kind: "ears", style: "cougar", color: "#b5885a", inner: "pink" },
            { kind: "muzzle", style: "cat", color: "white" }, { kind: "whiskers" },
            { kind: "cowboy", color: "s", band: "p", label: "Wilber's cowboy hat" },
            { kind: "bandana_neck", color: "p", label: "Red bandana" },
            { kind: "pin", icon: "cactus", color: "s", iconColor: "#4f8a3a", label: "Saguaro pin" },
        ],
    },
    "9": { // Arizona State Sun Devils
        story: "Sparky and the pitchfork salute, under the Tempe sun",
        motion: "strut",
        parts: [
            { kind: "horns", style: "devil", color: "s", label: "Sun Devil horns" },
            { kind: "mustache", style: "chevron", color: "black" },
            { kind: "tail", style: "devil", color: "s", color2: "s" },
            { kind: "pitchfork", color: "p", label: "Pitchfork" },
            { kind: "sunglasses", style: "wayfarer", frame: "s", label: "Desert shades" },
        ],
    },
    "8": { // Arkansas Razorbacks
        story: "Fans' foam hog hats and the ‘Woo Pig Sooie’ call",
        motion: "strut",
        parts: [
            { kind: "hog_hat", color: "p", label: "Foam hog hat" },
            { kind: "megaphone", color: "p", stripe: "white", label: "Megaphone for the Hog Call" },
            { kind: "jersey", color: "p", trim: "white", number: "01", label: "Cardinal jersey" },
        ],
    },
    "2032": { // Arkansas State Red Wolves
        story: "Howl the Red Wolf, a native canid of the region",
        motion: "hop",
        parts: [
            { kind: "ears", style: "wolf", color: "#a8452a", inner: "#2a1a10" },
            { kind: "muzzle", style: "wolf", color: "#e8d0b0" },
            { kind: "tail", style: "wolf", color: "#a8452a", color2: "#2a1a10" },
            { kind: "scarf", color: "p", color2: "black", label: "Scarlet-and-black scarf" },
        ],
    },
    "2029": { // Arkansas-Pine Bluff Golden Lions
        story: "Golden Lions and the Marching Musical Machine of the Mid-South (M4)",
        colors: { p: "#e0aa0f", s: "#1d1d21" },
        motion: "march",
        parts: [
            { kind: "mane", color: "#c8902a", color2: "#9a6a1a", label: "Golden mane" },
            { kind: "ears", style: "lion", color: "#d9a43a", inner: "#9a6a1a" },
            { kind: "tail", style: "lion", color: "#d9a43a", color2: "#7a4a1a" },
            { kind: "bass_drum", color: "p", rim: "black", label: "M4 bass drum" },
        ],
    },
    "349": { // Army Black Knights
        story: "West Point cadets: gray dress coat, the knight's helm, and the mules",
        motion: "march",
        parts: [
            { kind: "knight_helmet", color: "#3a3d44", plume: "s", label: "Black Knight sallet" },
            { kind: "coat", color: "#8c9097", trim: "black", rows: 3, buttons: "brass", label: "Cadet gray coatee" },
            { kind: "sword", saber: true, guard: "gold", label: "Cadet saber" },
        ],
    },
    "2": { // Auburn Tigers
        story: "Aubie the Tiger and the ‘War Eagle’ battle cry; rolling Toomer's Corner",
        motion: "hop",
        parts: [
            { kind: "ears", style: "tiger", color: "s", inner: "white" },
            { kind: "markings", style: "stripes", color: "p" },
            { kind: "muzzle", style: "cat", color: "white" }, { kind: "whiskers" },
            { kind: "tail", style: "tiger", color: "s", color2: "p" },
            { kind: "flag", color: "p", color2: "s", stripes: 2, raise: 30, label: "War Eagle flag" },
        ],
    },
    "2046": { // Austin Peay Governors
        story: "Named for Gov. Austin Peay; ‘Let's Go Peay!’",
        colors: { p: "#8e0b0b", s: "#f7f5ef" },
        motion: "strut",
        parts: [
            { kind: "top_hat", color: "black", band: "p", label: "Statesman's top hat" },
            { kind: "bow_tie", color: "p", collar: true },
            { kind: "sash", color: "p", medal: true, label: "Governor's sash" },
            { kind: "gavel", label: "Gavel" },
        ],
    },
    "252": { // BYU Cougars
        story: "Cosmo the Cougar, famous for dance routines, and Utah's Rocky Mountain snow",
        motion: "hop",
        parts: [
            { kind: "ears", style: "cougar", color: "#b5885a", inner: "pink" },
            { kind: "muzzle", style: "cat", color: "white" }, { kind: "whiskers" },
            { kind: "jersey", color: "p", trim: "white", number: "00", label: "Cosmo's #00 jersey" },
            { kind: "beanie", color: "p", cuff: "white", label: "Ski beanie" },
        ],
    },
    "2050": { // Ball State Cardinals
        story: "Charlie Cardinal of Muncie, Indiana",
        motion: "flap",
        parts: [
            { kind: "crest", style: "cardinal", color: "red", color2: "#a00d20", label: "Cardinal crest" },
            { kind: "plumage", style: "mask", color: "black" },
            { kind: "beak", style: "cone", color: "orange" },
            { kind: "wings", color: "red", color2: "#a00d20" },
            { kind: "pin", icon: "corn", color: "white", label: "Indiana cornfield pin" },
        ],
    },
    "239": { // Baylor Bears
        story: "Bears in green and gold; Baylor kept live bears on campus for decades",
        motion: "hop",
        parts: [
            { kind: "ears", style: "bear", color: "#3a2a1e", inner: "#6b4a2b" },
            { kind: "muzzle", style: "bear", color: "#c8a878" },
            { kind: "tail", style: "stub", color: "#3a2a1e" },
            { kind: "sweater", color: "p", trim: "s", emblem: true, label: "Green-and-gold letterman" },
            { kind: "flower", type: "bluebonnet", label: "Texas bluebonnet" },
        ],
    },
    "91": { // Bellarmine Knights
        story: "Louisville's Knights, in scarlet and silver, from Derby City",
        colors: { p: "#b5121b", s: "#9aa3ad" },
        motion: "march",
        parts: [
            { kind: "knight_helmet", color: "silver", plume: "p" },
            { kind: "chainmail", tabard: "p", charge: "star", chargeColor: "white", label: "Scarlet tabard" },
            { kind: "flower", type: "rose", color: "red", label: "Derby rose" },
        ],
    },
    "2057": { // Belmont Bruins
        story: "Belmont sits on Nashville's Music Row; famous for its music-business school",
        colors: { p: "#182142", s: "#c9262d" },
        motion: "hop",
        parts: [
            { kind: "ears", style: "bear", color: "#5a3a22", inner: "#8b5a2b" },
            { kind: "muzzle", style: "bear", color: "#c8a878" },
            { kind: "cowboy", color: "p", band: "s", label: "Music Row hat" },
            { kind: "guitar", color: "#c98b45", label: "Acoustic guitar" },
        ],
    },
    "2065": { // Bethune-Cookman Wildcats
        story: "The Marching Wildcats of Daytona Beach",
        colors: { p: "#7b1831", s: "#e9aa12" },
        motion: "march",
        parts: [
            { kind: "ears", style: "cougar", color: "p", inner: "s" },
            { kind: "shako", color: "p", plume: "s", label: "Band shako" },
            { kind: "coat", color: "p", trim: "s", braid: "gold", label: "Band coat" },
            { kind: "mace", cord: "p", cord2: "s", label: "Drum major mace" },
        ],
    },
    "2066": { // Binghamton Bearcats
        story: "Baxter the Bearcat (a binturong) in Southern Tier green",
        colors: { p: "#00614A", s: "#f0f0f0" },
        motion: "hop",
        parts: [
            { kind: "ears", style: "round", color: "#2a2a2a", inner: "#5a5a5a" },
            { kind: "muzzle", style: "cat", color: "#7d8791" }, { kind: "whiskers", color: "white" },
            { kind: "tail", style: "bushy", color: "#2a2a2a", color2: "#2a2a2a" },
            { kind: "scarf", color: "p", color2: "white", label: "Green-and-white scarf" },
        ],
    },
    "68": { // Boise State Broncos
        story: "Blue turf, Buster Bronco, and Idaho potatoes",
        motion: "ride",
        parts: [
            { kind: "horse", coat: "#d9772f", mane: "#3a2a1a", tack: "western", blanket: "p", blanket2: "s", socks: [1, 0, 0, 1], label: "Bronco" },
            { kind: "cowboy", color: "p", band: "s", label: "Blue cowboy hat" },
            { kind: "potato", hand: "B", label: "Idaho potato" },
        ],
    },
    "103": { // Boston College Eagles
        story: "Baldwin the Eagle and the Red Bandana game honoring alumnus Welles Crowther",
        motion: "flap",
        parts: [
            { kind: "crest", style: "eagle", color: "white", depth: 0.36, label: "Bald eagle hood" },
            { kind: "beak", style: "hooked", color: "gold" },
            { kind: "wings", color: "#5a3a22", color2: "#3d2716" },
            { kind: "tail", style: "eagle", color: "white" },
            { kind: "bandana_neck", color: "red", label: "Red bandana (Welles Crowther)" },
        ],
    },
    "104": { // Boston University Terriers
        story: "Rhett the Boston Terrier, the city's official dog",
        motion: "hop",
        parts: [
            { kind: "ears", style: "dog_pointy", color: "#1d1d21", inner: "pink", size: 0.9 },
            { kind: "markings", style: "blaze", color: "white" },
            { kind: "muzzle", style: "bulldog", color: "white" },
            { kind: "collar", color: "p", label: "Scarlet collar" },
            { kind: "fish", color: "#c8a878", label: "Cod (Massachusetts' sacred cod)" },
        ],
    },
    "189": { // Bowling Green Falcons
        story: "Freddie and Frieda Falcon in orange and brown",
        motion: "flap",
        parts: [
            { kind: "crest", style: "hawk", color: "p", color2: "s" },
            { kind: "beak", style: "hooked", color: "gold" },
            { kind: "wings", color: "s", color2: "p" },
            { kind: "sweater", color: "s", trim: "p", chevron: true, label: "Brown-and-orange sweater" },
        ],
    },
    "71": { // Bradley Braves
        story: "Peoria's Braves; Bradley's mascot is Kaboom! the gargoyle, from the campus architecture",
        motion: "hop",
        parts: [
            { kind: "wings", style: "bat", color: "#7d8791", color2: "#5a5f66", label: "Gargoyle wings (Kaboom!)" },
            { kind: "horns", style: "goat", color: "#7d8791" },
            { kind: "scarf", color: "p", color2: "white", label: "Red-and-white scarf" },
            { kind: "basketball" },
        ],
    },
    "225": { // Brown Bears
        story: "Bruno the Bear of Providence, the Ocean State",
        colors: { p: "#4e3629", s: "#c00404" },
        motion: "hop",
        parts: [
            { kind: "ears", style: "bear", color: "#6b4226", inner: "#3a2414" },
            { kind: "muzzle", style: "bear", color: "#c8a878" },
            { kind: "scarf", color: "p", color2: "s", color3: "white", label: "Brown-and-red scarf" },
            { kind: "anchor", label: "Anchor (Rhode Island's state seal)" },
        ],
    },
    "2803": { // Bryant Bulldogs
        story: "Tupper the Bulldog of Smithfield, Rhode Island, black and gold",
        colors: { p: "#1d1d21", s: "#b9975b" },
        motion: "hop",
        parts: [
            { kind: "ears", style: "bulldog", color: "#d9b88a", inner: "pink" },
            { kind: "muzzle", style: "bulldog", color: "#d9b88a" },
            { kind: "sweater", color: "p", trim: "s", emblem: true, label: "Black-and-gold sweater" },
            { kind: "clipboard", color: "s", label: "Clipboard (a business school)" },
        ],
    },
    "2083": { // Bucknell Bison
        story: "Bucknell's Bison on the Susquehanna, orange and blue",
        colors: { p: "#003865", s: "#e87722" },
        motion: "hop",
        parts: [
            { kind: "bisonHump", color: "#5a3a22", label: "Bison mane" },
            { kind: "horns", style: "bison", color: "#2a2420" },
            { kind: "muzzle", style: "bison", color: "#3a2618" },
            { kind: "scarf", color: "s", color2: "p", label: "Orange-and-blue scarf" },
        ],
    },
    "2084": { // Buffalo Bulls
        story: "Victor E. Bull of Buffalo, snowiest big city in the East",
        motion: "hop",
        parts: [
            { kind: "horns", style: "bull", color: "white", tip: "#3a2a1a" },
            { kind: "ears", style: "bison", color: "p" },
            { kind: "muzzle", style: "bison", color: "#d8dde5" },
            { kind: "beanie", color: "p", cuff: "white", flaps: true, label: "Lake-effect beanie" },
            { kind: "snowball", label: "Snowball" },
        ],
    },
    "2086": { // Butler Bulldogs
        story: "Butler Blue, the live English bulldog of Hinkle Fieldhouse",
        colors: { p: "#13294b", s: "#7d8791" },
        motion: "hop",
        parts: [
            { kind: "ears", style: "bulldog", color: "#e8dcc8", inner: "pink" },
            { kind: "muzzle", style: "bulldog", color: "#e8dcc8", tongue: true },
            { kind: "jersey", color: "p", trim: "white", number: "00", label: "Hinkle-blue jersey" },
            { kind: "bone", label: "Bone" },
        ],
    },
    "13": { // Cal Poly Mustangs
        story: "Musty the Mustang; Cal Poly's agricultural roots in San Luis Obispo",
        colors: { p: "#154734", s: "#bd8b13" },
        motion: "ride",
        parts: [
            { kind: "horse", coat: "#8b5a2b", mane: "#2a1a10", blanket: "p", blanket2: "s", socks: [0, 0, 1, 1], label: "Mustang" },
            { kind: "straw", band: "p", label: "Ranch straw hat" },
        ],
    },
};
