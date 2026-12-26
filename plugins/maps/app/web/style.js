// The map's style (MapLibre's style specification) over OpenFreeMap's tiles, whose layers are OpenMapTiles'
// (openmaptiles.org/schema). Written here rather than taken from OpenFreeMap's styles: ~35 layers in the desk's colours
// (palette.js), from the ground up: land, water, roads, borders, names.
import { palette } from './palette.js'
import { chargerLayers, chargerSource, pickedSource } from './chargers.js'
import { hereLayers, hereSource } from './here.js'
import { routeLayers, routeSource } from './route.js'
import { serviceLayers, serviceSources } from './services.js'
import { trafficLayers, trafficRoads, trafficSources } from './traffic.js'

const WIDE = ['motorway', 'trunk'], MAIN = ['primary', 'secondary'], STREET = ['tertiary', 'minor'],
      SMALL = ['service', 'track'], FOOT = ['path']
const isClass = list => ['match', ['get', 'class'], list, true, false]
const byZoom = (...stops) => ['interpolate', ['exponential', 1.5], ['zoom'], ...stops]
const fade = (from, to) => ['interpolate', ['linear'], ['zoom'], from, 0, to, 1]

export function style(look, font, lang) {
    const p = palette(look)
    const layers = []
    const layer = (type, id, source, paint, more = {}) => {
        const { filter, minzoom, maxzoom, layout = {} } = more
        const l = { id, type, source: 'osm', 'source-layer': source, paint, layout }
        if (filter) l.filter = filter
        if (minzoom) l.minzoom = minzoom
        if (maxzoom) l.maxzoom = maxzoom
        layers.push(l)
    }
    const fill = (...a) => layer('fill', ...a), line = (...a) => layer('line', ...a)
    // The place's name in the user's language where OSM has it, else as it is written there
    const name = ['coalesce', ['get', 'name:' + lang], ['get', 'name']]
    const text = (id, source, size, colour, more = {}) => {
        const { weight = 500, layout = {}, paint = {}, ...rest } = more
        layer('symbol', id, source,
              { 'text-color': colour, 'text-halo-color': p.halo, 'text-halo-width': 1.4, 'text-halo-blur': 0.4, ...paint },
              { ...rest, layout: { 'text-field': name, 'text-font': [font + (weight > 500 ? ' Bold' : ' Medium')],
                                   'text-size': size, 'text-max-width': 8, 'text-padding': 6, ...layout } })
    }

    layers.push({ id: 'land', type: 'background', paint: { 'background-color': p.land } })
    fill('built', 'landuse', { 'fill-color': p.built },
         { filter: isClass(['residential', 'suburb', 'neighbourhood', 'commercial', 'industrial', 'retail']) })
    fill('wood', 'landcover', { 'fill-color': p.wood, 'fill-opacity': ['match', ['get', 'class'], 'wood', 1, 0.55] },
         { filter: isClass(['wood', 'grass', 'wetland']) })
    fill('park', 'park', { 'fill-color': p.wood, 'fill-opacity': 0.5 })
    fill('green', 'landuse', { 'fill-color': p.wood, 'fill-opacity': 0.6 },
         { filter: isClass(['cemetery', 'pitch', 'stadium', 'zoo']) })
    fill('water', 'water', { 'fill-color': p.water }, { filter: ['!=', ['get', 'brunnel'], 'tunnel'] })
    line('waterway', 'waterway', { 'line-color': p.waterLine, 'line-width': byZoom(8, 0.5, 20, 7) },
         { filter: ['!=', ['get', 'brunnel'], 'tunnel'] })
    fill('runway-area', 'aeroway', { 'fill-color': p.building }, { minzoom: 11, filter: ['==', ['geometry-type'], 'Polygon'] })
    line('runway', 'aeroway', { 'line-color': p.street, 'line-width': byZoom(11, 1, 17, 22) },
         { minzoom: 11, filter: isClass(['runway', 'taxiway']) })
    fill('building', 'building', { 'fill-color': p.building, 'fill-opacity': fade(13.2, 14.5) }, { minzoom: 13 })

    // Roads: the casings of all under the fills of all, so a crossing is open; tunnels fainter
    const round = { 'line-cap': 'round', 'line-join': 'round' }
    const roads = [
        ['service', SMALL, p.road, [13, 0.4, 16, 3, 20, 14], 13.5],
        ['street', STREET, p.street, [10.5, 0.4, 14, 2.4, 20, 26], 10.5],
        ['main', MAIN, p.main, [7, 0.4, 13, 3, 20, 32], 7],
        ['motorway', WIDE, p.motorway, [5.5, 0.4, 9, 1.7, 13, 4, 20, 36], 5.5]
    ]
    const road = list => ['all', isClass(list), ['==', ['geometry-type'], 'LineString']]
    const seen = ['match', ['get', 'brunnel'], 'tunnel', 0.4, 1]
    line('path', 'transportation', { 'line-color': p.path, 'line-width': byZoom(14, 0.7, 20, 4), 'line-dasharray': [2, 1.5] },
         { minzoom: 14, filter: road(FOOT) })
    for (const [id, list, , w, from] of roads)
        line(id + '-casing', 'transportation',
             { 'line-color': p.casing, 'line-width': byZoom(...w.map((v, i) => i % 2 ? v + (i > 2 ? 1.6 : 0) : v)), 'line-opacity': seen },
             { minzoom: Math.max(from, 9), filter: road(list), layout: { ...round, 'line-cap': 'butt' } })
    for (const [id, list, colour, w, from] of roads)
        line(id, 'transportation', { 'line-color': colour, 'line-width': byZoom(...w), 'line-opacity': seen },
             { minzoom: from, filter: road(list), layout: round })
    line('rail', 'transportation', { 'line-color': p.rail, 'line-width': byZoom(10, 0.5, 16, 1.6, 20, 3),
                                      'line-opacity': ['*', seen, ['match', ['get', 'class'], 'transit', 0.45, 1]] },       // trams run along streets: quieter
         { minzoom: 10, filter: ['all', isClass(['rail', 'transit']), ['!', ['has', 'service']]] })
    line('ferry', 'transportation', { 'line-color': p.waterLabel, 'line-width': 1, 'line-dasharray': [4, 4], 'line-opacity': 0.3 },
         { minzoom: 8, filter: isClass(['ferry']) })

    line('region', 'boundary', { 'line-color': p.border, 'line-width': 0.8, 'line-dasharray': [3, 3], 'line-opacity': 0.4 },
         { minzoom: 5, filter: ['all', ['==', ['get', 'admin_level'], 4], ['!=', ['get', 'maritime'], 1]] })
    line('country', 'boundary', { 'line-color': p.border, 'line-width': byZoom(2, 0.8, 10, 2.2), 'line-opacity': 0.8 },
         { filter: ['all', ['==', ['get', 'admin_level'], 2], ['!=', ['get', 'maritime'], 1]] })

    layers.push(...hereLayers(), ...routeLayers(look, p), ...trafficRoads(look))

    // Names. The later a layer, the earlier it gets its room: the small ones first
    const along = { 'symbol-placement': 'line', 'text-rotation-alignment': 'map', 'text-max-angle': 30, 'text-padding': 2 }
    text('house', 'housenumber', 10, p.quiet, { minzoom: 17, layout: { 'text-field': ['get', 'housenumber'] } })
    layer('circle', 'poi-dot', 'poi', { 'circle-color': p.poi, 'circle-radius': byZoom(15, 2, 19, 4),
          'circle-stroke-color': p.halo, 'circle-stroke-width': 1 },
          { minzoom: 15.5, filter: ['<=', ['get', 'rank'], 12] })
    text('poi', 'poi', 11, p.quiet, { minzoom: 15.5, filter: ['<=', ['get', 'rank'], 12],
         layout: { 'text-anchor': 'top', 'text-offset': [0, 0.6], 'text-optional': true } })
    text('road-name', 'transportation_name', byZoom(12, 10, 17, 13), p.quiet,
         { minzoom: 12.5, filter: ['!', isClass(WIDE.concat('ferry'))], layout: along })
    text('road-number', 'transportation_name', 10, p.quiet, { minzoom: 8, weight: 700,
         filter: ['all', isClass(WIDE.concat('primary')), ['has', 'ref'], ['<=', ['get', 'ref_length'], 6]],
         layout: { 'text-field': ['get', 'ref'], 'symbol-placement': 'line', 'symbol-spacing': 400, 'text-rotation-alignment': 'viewport' } })
    text('park-name', 'park', 11, p.woodLabel, { minzoom: 12, filter: ['==', ['geometry-type'], 'Point'] })
    text('station', 'poi', 11.5, p.poi, { minzoom: 12.5, weight: 700,
         filter: ['all', isClass(['railway']), ['match', ['get', 'subclass'], ['station', 'halt', 'subway'], true, false]] })
    text('airport', 'aerodrome_label', 12, p.poi, { minzoom: 9, filter: ['has', 'iata'] })
    text('river-name', 'waterway', 11, p.waterLabel, { minzoom: 11, layout: { ...along, 'text-letter-spacing': 0.08 } })
    // Seas and lakes from afar; bays and straits, of which a coast is full, only once close
    const open = isClass(['ocean', 'sea', 'lake']), point = ['==', ['geometry-type'], 'Point']
    text('strait-name', 'water_name', 11, p.waterLabel, { minzoom: 12.5, filter: ['all', point, ['!', open]] })
    text('sea-name', 'water_name', byZoom(3, 10.5, 12, 13), p.waterLabel,
         { filter: ['all', point, open], layout: { 'text-letter-spacing': 0.06 } })
    text('suburb', 'place', byZoom(10, 10, 15, 13), p.quiet,
         { minzoom: 10.5, maxzoom: 16, filter: isClass(['suburb', 'quarter', 'neighbourhood', 'hamlet', 'island']) })
    // A name whose place a charging point's mark has taken moves beside it, rather than going away
    // (in ems; the far ones clear a big ring)
    const off = (y, x) => ['top', [0, y], 'bottom', [0, -y], 'left', [x, 0], 'right', [-x, 0]]
    const aside = { 'text-variable-anchor-offset': ['center', [0, 0], ...off(1, 1.4), ...off(2.1, 2.3)], 'text-justify': 'auto' }
    text('village', 'place', byZoom(9, 10.5, 15, 16), p.label, { minzoom: 8.5, maxzoom: 16, filter: isClass(['village']), layout: aside })
    const order = { ...aside, 'symbol-sort-key': ['coalesce', ['get', 'rank'], 99] }
    text('town', 'place', byZoom(6, 10.5, 14, 19), p.label, { minzoom: 6, maxzoom: 16, filter: isClass(['town']), layout: order })
    text('city', 'place', byZoom(4, 11, 12, 23), p.label, { minzoom: 3.5, maxzoom: 15, weight: 700, filter: isClass(['city']), layout: order })
    text('country-name', 'place', byZoom(1, 10, 6, 17), p.label, { maxzoom: 7, weight: 700, filter: isClass(['country']),
         layout: { ...order, 'text-letter-spacing': 0.04 } })

    layers.push(...trafficLayers(), ...chargerLayers(look, font), ...serviceLayers(look, font))

    return {
        version: 8,
        sources: { osm: { type: 'vector', url: 'https://tiles.openfreemap.org/planet' }, route: routeSource(), here: hereSource(), chargers: chargerSource(), charger: pickedSource(), ...serviceSources(), ...trafficSources() },
        // No glyphs: MapLibre then draws the letters from the machine's own fonts, the desk's
        layers
    }
}
