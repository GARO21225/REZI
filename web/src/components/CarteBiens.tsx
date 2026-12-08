import { useEffect, useRef } from "react";
import maplibregl, { type GeoJSONSource } from "maplibre-gl";

// Tuiles : par défaut OpenStreetMap (usage modéré, attribution obligatoire). En production,
// définir VITE_TUILES_URL vers un serveur de tuiles auto-hébergé ou un fournisseur.
const TUILES = import.meta.env.VITE_TUILES_URL || "https://tile.openstreetmap.org/{z}/{x}/{y}.png";

export const STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: { fond: { type: "raster", tiles: [TUILES], tileSize: 256, attribution: "© contributeurs OpenStreetMap" } },
  layers: [{ id: "fond", type: "raster", source: "fond" }],
};

interface Props { biens?: GeoJSON.FeatureCollection; zones?: GeoJSON.FeatureCollection; centre?: [number, number]; zoom?: number; hauteur?: string }

export default function CarteBiens({ biens, zones, centre = [-4.0083, 5.36], zoom = 11, hauteur = "70vh" }: Props) {
  const el = useRef<HTMLDivElement>(null);
  const carte = useRef<maplibregl.Map | null>(null);

  useEffect(() => {
    if (!el.current) return;
    const m = new maplibregl.Map({ container: el.current, style: STYLE, center: centre, zoom });
    m.addControl(new maplibregl.NavigationControl(), "top-right");
    m.addControl(new maplibregl.ScaleControl({ unit: "metric" }));
    m.on("load", () => {
      m.addSource("zones", { type: "geojson", data: zones ?? { type: "FeatureCollection", features: [] } });
      m.addLayer({ id: "zones", type: "fill", source: "zones", paint: { "fill-color": ["match", ["get", "type"], "zone_inondable", "#0ea5e9", "zone_non_aedificandi", "#ef4444", "#6366f1"], "fill-opacity": 0.18 } });
      m.addLayer({ id: "zones-bord", type: "line", source: "zones", paint: { "line-color": "#4f46e5", "line-width": 1 } });
      m.addSource("biens", { type: "geojson", data: biens ?? { type: "FeatureCollection", features: [] }, cluster: true, clusterRadius: 40 });
      m.addLayer({ id: "groupes", type: "circle", source: "biens", filter: ["has", "point_count"], paint: { "circle-color": "#4f46e5", "circle-radius": 18, "circle-opacity": 0.85 } });
      m.addLayer({ id: "groupes-nb", type: "symbol", source: "biens", filter: ["has", "point_count"], layout: { "text-field": ["get", "point_count_abbreviated"], "text-size": 12 }, paint: { "text-color": "#fff" } });
      m.addLayer({ id: "biens", type: "circle", source: "biens", filter: ["!", ["has", "point_count"]], paint: { "circle-color": "#f59e0b", "circle-radius": 7, "circle-stroke-width": 2, "circle-stroke-color": "#fff" } });
      m.on("click", "biens", (e) => {
        const f = e.features?.[0];
        if (!f) return;
        const p = f.properties as Record<string, string>;
        // Texte inséré via textContent : aucune donnée n'est interprétée comme HTML
        const div = document.createElement("div");
        const t = document.createElement("strong"); t.textContent = p.titre; div.appendChild(t);
        const r = document.createElement("p"); r.textContent = `${p.reference} · ${Number(p.prix).toLocaleString("fr-FR")} ${p.devise === "XOF" ? "FCFA" : p.devise}`; div.appendChild(r);
        new maplibregl.Popup().setLngLat((f.geometry as GeoJSON.Point).coordinates as [number, number]).setDOMContent(div).addTo(m);
      });
      m.on("click", "groupes", (e) => m.easeTo({ center: e.lngLat, zoom: m.getZoom() + 2 }));
    });
    carte.current = m;
    return () => m.remove();
    // La carte est créée une fois ; les données sont mises à jour ci-dessous
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const m = carte.current;
    const maj = () => {
      if (biens) (m?.getSource("biens") as GeoJSONSource | undefined)?.setData(biens);
      if (zones) (m?.getSource("zones") as GeoJSONSource | undefined)?.setData(zones);
    };
    if (m?.isStyleLoaded()) maj(); else m?.once("load", maj);
  }, [biens, zones]);

  return <div ref={el} style={{ height: hauteur }} className="w-full overflow-hidden rounded-2xl border border-stone-200" />;
}
