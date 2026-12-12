import geo from './indiaGeo.json';

export const State = {
  getStatesOfCountry: (countryCode) => (countryCode === 'IN' ? geo.states.slice() : []),
};

export const City = {
  getCitiesOfState: (countryCode, stateCode) =>
    countryCode === 'IN' && stateCode ? (geo.citiesByState[stateCode] || []).slice() : [],
};
