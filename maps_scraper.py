"""
Maps Scraper - Pincode + Radius + Road Distance
Uses Mapbox APIs + OSRM for routing.
"""

import requests
import json
import time
import math
from typing import List, Dict, Optional, Tuple

MAPBOX_ACCESS_TOKEN = ''
OSRM_BASE = 'https://router.project-osrm.org'


def geocode_pincode(pincode: str) -> Optional[Tuple[float, float]]:
    """Convert pincode to lat/lng using Mapbox Geocoding API."""
    if MAPBOX_ACCESS_TOKEN:
        url = f'https://api.mapbox.com/geocoding/v5/mapbox.places/{pincode}.json'
        params = {'access_token': MAPBOX_ACCESS_TOKEN}
        resp = requests.get(url, params=params, timeout=10).json()
        if resp.get('features'):
            feature = resp['features'][0]
            coords = feature['geometry']['coordinates']
            return (coords[1], coords[0])  # Mapbox returns [lng, lat]
    return None


def search_places(query: str, lat: float, lng: float, radius: int) -> List[Dict]:
    """Search for places near coordinates using Mapbox Search API."""
    if MAPBOX_ACCESS_TOKEN:
        url = f'https://api.mapbox.com/datasets/v1/{MAPBOX_ACCESS_TOKEN}/9b4d3c2d-6e7a-4f8a-9d3c-1a2b3c4d5e6f/points'
        params = {
            'access_token': MAPBOX_ACCESS_TOKEN,
            'limit': 50,
            'radius': radius,
            'coordinates': f'{lng},{lat}'
        }
        resp = requests.get(url, params=params, timeout=10).json()
        results = []
        for feature in resp.get('features', []):
            properties = feature.get('properties', {})
            geometry = feature.get('geometry', {})
            if geometry.get('type') == 'Point':
                coords = geometry['coordinates']
                results.append({
                    'name': properties.get('name', ''),
                    'address': properties.get('address', ''),
                    'place_id': properties.get('id', ''),
                    'lat': coords[1],
                    'lng': coords[0],
                    'rating': properties.get('rating'),
                    'total_ratings': properties.get('rating_count', 0),
                    'types': properties.get('category', '').split('|') if properties.get('category') else []
                })
        return results
    return []


def get_road_distance_osrm(from_lat: float, from_lng: float, to_lat: float, to_lng: float) -> Optional[Dict]:
    """Get road distance and duration using OSRM."""
    url = f'{OSRM_BASE}/route/v1/driving/{from_lng},{from_lat};{to_lng},{to_lat}'
    params = {'overview': 'false', 'alternatives': 'false'}
    try:
        resp = requests.get(url, params=params, timeout=10).json()
        if resp.get('code') == 'Ok' and resp.get('routes'):
            route = resp['routes'][0]
            return {
                'distance_meters': route['distance'],
                'distance_km': round(route['distance'] / 1000, 1),
                'duration_seconds': route['duration'],
                'duration_mins': round(route['duration'] / 60, 1)
            }
    except Exception:
        pass
    return None


def expand_search(query: str, pincode: str, start_radius: int = 1000, max_radius: int = 50000, min_distance: int = 0, max_distance: int = 50000) -> Dict:
    """Search incrementally, expanding radius until results found."""
    coords = geocode_pincode(pincode)
    if not coords:
        return {'success': False, 'error': f'Could not geocode pincode: {pincode}'}

    lat, lng = coords
    radius_steps = [1000, 2000, 5000, 10000, 20000, 30000, 50000]
    all_results = []

    for radius in radius_steps:
        if radius < start_radius:
            continue
        if radius > max_radius:
            break

        results = search_places(query, lat, lng, radius)
        if results:
            # Calculate road distance to each result
            filtered_results = []
            for place in results[:10]:
                dist = get_road_distance_osrm(lat, lng, place['lat'], place['lng'])
                if dist:
                    place['road_distance_km'] = dist['distance_km']
                    place['road_duration_mins'] = dist['duration_mins']
                else:
                    # Fallback: straight-line approximation
                    dlat = place['lat'] - lat
                    dlng = place['lng'] - lng
                    straight_km = math.sqrt(dlat**2 + dlng**2) * 111
                    place['road_distance_km'] = round(straight_km * 1.4, 1)
                    place['road_duration_mins'] = round(straight_km * 1.4 / 40 * 60, 0)

                # Apply distance filter
                if min_distance <= place.get('road_distance_km', 0) <= max_distance:
                    filtered_results.append(place)

            all_results = filtered_results
            if all_results:  # Only continue if we have filtered results
                nearest = min(all_results, key=lambda p: p.get('road_distance_km', 9999))

                return {
                    'success': True,
                    'query': query,
                    'pincode': pincode,
                    'center': {'lat': lat, 'lng': lng},
                    'results': all_results,
                    'result_count': len(all_results),
                    'search_radius_km': radius / 1000,
                    'nearest': {
                        'name': nearest['name'],
                        'address': nearest['address'],
                        'road_distance_km': nearest.get('road_distance_km'),
                        'road_duration_mins': nearest.get('road_duration_mins')
                    },
                    'message': f'Found {len(all_results)} results within {radius/1000}km radius (filtered {min_distance/1000}-{max_distance/1000}km)'
                }

    # No results found within max radius after filtering
    # Find nearest places by searching at max radius
    fallback_results = search_places(query, lat, lng, max_radius)
    if fallback_results:
        filtered_fallback = []
        for place in fallback_results[:10]:
            dist = get_road_distance_osrm(lat, lng, place['lat'], place['lng'])
            if dist:
                place['road_distance_km'] = dist['distance_km']

            if min_distance <= place.get('road_distance_km', 0) <= max_distance:
                filtered_fallback.append(place)

        if filtered_fallback:
            nearest = min(filtered_fallback, key=lambda p: p.get('road_distance_km', 9999))
            nearest_dist = nearest.get('road_distance_km', max_radius / 1000)

            return {
                'success': True,
                'query': query,
                'pincode': pincode,
                'center': {'lat': lat, 'lng': lng},
                'results': filtered_fallback,
                'result_count': len(filtered_fallback),
                'search_radius_km': max_radius / 1000,
                'nearest': {
                    'name': nearest['name'],
                    'address': nearest['address'],
                    'road_distance_km': nearest_dist,
                    'road_duration_mins': nearest.get('road_duration_mins')
                },
                'message': f'No results within {start_radius/1000}km. Nearest "{query}" is {nearest_dist}km away by road (filtered {min_distance/1000}-{max_distance/1000}km)'
            }

    return {
        'success': False,
        'error': f'No results found within {min_distance/1000}-{max_distance/1000}km range near {pincode}',
        'center': {'lat': lat, 'lng': lng}
    }


if __name__ == '__main__':
    import sys
    pincode = sys.argv[1] if len(sys.argv) > 1 else '560001'
    query = sys.argv[2] if len(sys.argv) > 2 else 'apartments'
    radius = int(sys.argv[3]) if len(sys.argv) > 3 else 5000

    result = expand_search(query, pincode, start_radius=radius)
    print(json.dumps(result, indent=2))
