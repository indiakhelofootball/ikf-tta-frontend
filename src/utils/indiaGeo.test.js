import { State as LibState, City as LibCity } from 'country-state-city';
import { State, City } from './indiaGeo';

describe('indiaGeo matches country-state-city for India', () => {
  test('states: same entries, same order, same fields', () => {
    expect(State.getStatesOfCountry('IN')).toEqual(LibState.getStatesOfCountry('IN'));
  });

  test('cities of every state: same entries, same order, same fields', () => {
    const states = LibState.getStatesOfCountry('IN');
    expect(states.length).toBeGreaterThan(30);
    for (const s of states) {
      expect(City.getCitiesOfState('IN', s.isoCode)).toEqual(LibCity.getCitiesOfState('IN', s.isoCode));
    }
  });

  test('empty and unknown inputs answer like the library', () => {
    expect(City.getCitiesOfState('IN', '')).toEqual(LibCity.getCitiesOfState('IN', ''));
    expect(City.getCitiesOfState('IN', undefined)).toEqual([]);
    expect(City.getCitiesOfState('IN', 'ZZ')).toEqual(LibCity.getCitiesOfState('IN', 'ZZ'));
    expect(State.getStatesOfCountry('')).toEqual(LibState.getStatesOfCountry(''));
  });

  test('a caller sorting or pushing to a result does not change the next answer', () => {
    const first = State.getStatesOfCountry('IN');
    first.reverse();
    first.push({ name: 'x' });
    expect(State.getStatesOfCountry('IN')).toEqual(LibState.getStatesOfCountry('IN'));
    const cities = City.getCitiesOfState('IN', 'KA');
    cities.length = 0;
    expect(City.getCitiesOfState('IN', 'KA')).toEqual(LibCity.getCitiesOfState('IN', 'KA'));
  });
});
