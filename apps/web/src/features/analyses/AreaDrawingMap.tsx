import { useEffect, useId, useRef, useState } from "react";
import type { GeoJSONSource, Map as MapLibreMap } from "maplibre-gl";
import type { GeoJSONPolygon } from "../../api/types";

type Coordinate = [number, number];

export function AreaDrawingMap({ onAreaChange }: {
  onAreaChange: (area: GeoJSONPolygon | null) => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibreMap | null>(null);
  const verticesRef = useRef<Coordinate[]>([]);
  const [vertices, setVertices] = useState<Coordinate[]>([]);
  const [finished, setFinished] = useState(false);
  const finishedRef = useRef(false);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [longitude, setLongitude] = useState("82.612");
  const [latitude, setLatitude] = useState("24.13");
  const longitudeId = useId();
  const latitudeId = useId();

  function updateVertices(next: Coordinate[]) {
    verticesRef.current = next;
    setVertices(next);
  }

  useEffect(() => {
    let disposed = false;
    void import("maplibre-gl").then(({ Map, NavigationControl, AttributionControl }) => {
      if (disposed || !host.current) return;
      const instance = new Map({
        container: host.current,
        center: [82.612, 24.13],
        zoom: 12,
        renderWorldCopies: false,
        dragRotate: false,
        doubleClickZoom: false,
        attributionControl: false,
        style: {
          version: 8,
          sources: {
            osm: {
              type: "raster",
              tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
              tileSize: 256,
              maxzoom: 19,
              attribution: '<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>',
            },
            outline: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
          },
          layers: [
            { id: "base", type: "raster", source: "osm" },
            { id: "area-fill", type: "fill", source: "outline", paint: { "fill-color": "#00a586", "fill-opacity": 0.24 } },
            { id: "area-line", type: "line", source: "outline", paint: { "line-color": "#006756", "line-width": 3 } },
            { id: "area-vertices", type: "circle", source: "outline", paint: {
              "circle-color": "#006756", "circle-radius": 5, "circle-stroke-width": 2, "circle-stroke-color": "#fff",
            } },
          ],
        },
      });
      map.current = instance;
      instance.addControl(new NavigationControl({ showCompass: false }), "top-right");
      instance.addControl(new AttributionControl({ compact: false }), "bottom-right");
      instance.on("load", () => setReady(true));
      instance.on("click", ({ lngLat }) => {
        if (!finishedRef.current && verticesRef.current.length < 200) {
          const point = lngLat.wrap();
          updateVertices([...verticesRef.current, [Number(point.lng.toFixed(6)), Number(point.lat.toFixed(6))]]);
        }
      });
    }).catch(() => {
      if (!disposed) setError("The drawing map could not start. You can import or paste GeoJSON.");
    });
    return () => {
      disposed = true;
      map.current?.remove();
      map.current = null;
    };
  }, []);

  useEffect(() => {
    if (!ready) return;
    const features: GeoJSON.Feature[] = vertices.map((point) => ({
      type: "Feature", geometry: { type: "Point", coordinates: point }, properties: {},
    }));
    if (finished) {
      features.push({
        type: "Feature", geometry: { type: "Polygon", coordinates: [[...vertices, vertices[0]]] }, properties: {},
      });
    } else if (vertices.length > 1) {
      features.push({
        type: "Feature", geometry: { type: "LineString", coordinates: vertices }, properties: {},
      });
    }
    (map.current?.getSource("outline") as GeoJSONSource | undefined)?.setData({ type: "FeatureCollection", features });
  }, [ready, vertices, finished]);

  function addCenter() {
    const center = map.current?.getCenter().wrap();
    if (!center) return;
    updateVertices([...vertices, [Number(center.lng.toFixed(6)), Number(center.lat.toFixed(6))]]);
  }

  function jumpToCoordinates() {
    const lon = Number(longitude);
    const lat = Number(latitude);
    if (!longitude.trim() || !latitude.trim() || !Number.isFinite(lon) || !Number.isFinite(lat)
        || Math.abs(lon) > 180 || Math.abs(lat) > 84) {
      setError("Enter a longitude from −180 to 180 and a latitude from −84 to 84.");
      return;
    }
    setError("");
    map.current?.jumpTo({ center: [lon, lat], zoom: 12 });
  }

  return (
    <div className="stack">
      <div className="inline-actions">
        <div className="field">
          <label htmlFor={longitudeId}>Longitude</label>
          <input id={longitudeId} inputMode="decimal" value={longitude} onChange={(e) => setLongitude(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor={latitudeId}>Latitude</label>
          <input id={latitudeId} inputMode="decimal" value={latitude} onChange={(e) => setLatitude(e.target.value)} />
        </div>
        <button type="button" className="btn btn--secondary" disabled={!ready} onClick={jumpToCoordinates}>
          Center map
        </button>
      </div>
      <p className="field-hint">
        Pan or center the map, then click at least three corners around your study area. Finish the outline to use it.
      </p>
      <div className="map-canvas-shell map-canvas-shell--compact">
        <div ref={host} className="maplibre-host" role="region" aria-label="Study area drawing map" />
      </div>
      {error && <p role="alert">{error}</p>}
      <div className="inline-actions">
        <button type="button" className="btn btn--secondary" disabled={!ready || finished || vertices.length >= 200} onClick={addCenter}>
          Add map center
        </button>
        <button type="button" className="btn btn--secondary" disabled={finished || !vertices.length}
          onClick={() => updateVertices(vertices.slice(0, -1))}>
          Undo corner
        </button>
        <button type="button" className="btn btn--secondary" disabled={!vertices.length} onClick={() => {
          finishedRef.current = false;
          setFinished(false);
          updateVertices([]);
          onAreaChange(null);
        }}>
          Clear outline
        </button>
        <button type="button" className="btn" disabled={vertices.length < 3 || finished} onClick={() => {
          finishedRef.current = true;
          setFinished(true);
          onAreaChange({ type: "Polygon", coordinates: [[...vertices, vertices[0]]] });
        }}>
          Finish outline
        </button>
      </div>
      <p className="field-hint" role="status">
        {finished ? "Study area selected." : `${vertices.length} corners placed.`}
      </p>
    </div>
  );
}
