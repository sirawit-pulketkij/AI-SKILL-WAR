/** Bangkok Metropolis bounding box, matching the backend. */
export const BKK_BOUNDS = { minLng: 100.32, minLat: 13.49, maxLng: 100.95, maxLat: 13.96 };

export function inBangkok(lat: number, lng: number): boolean {
  return lat >= BKK_BOUNDS.minLat && lat <= BKK_BOUNDS.maxLat && lng >= BKK_BOUNDS.minLng && lng <= BKK_BOUNDS.maxLng;
}
