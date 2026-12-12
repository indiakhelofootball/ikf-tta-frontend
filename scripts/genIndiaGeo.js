// Writes src/utils/indiaGeo.json: India's states and cities, taken from the
// installed `country-state-city` package. The app only ever asks that package
// about India, but importing it ships every city in the world (about 2.3 MB of
// the 4.2 MB compressed bundle). Re-run this after upgrading the package; the
// indiaGeo test fails until you do.

const fs = require('fs');
const path = require('path');
const { State, City } = require('country-state-city');

const states = State.getStatesOfCountry('IN');
const citiesByState = {};
for (const s of states) {
  citiesByState[s.isoCode] = City.getCitiesOfState('IN', s.isoCode);
}

const out = path.join(__dirname, '..', 'src', 'utils', 'indiaGeo.json');
fs.writeFileSync(out, JSON.stringify({ states, citiesByState }));
const cityCount = Object.values(citiesByState).reduce((n, list) => n + list.length, 0);
console.log(`indiaGeo.json: ${states.length} states, ${cityCount} cities`);
