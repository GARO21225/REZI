import { useEffect, useRef } from "react";
import maplibregl, { type GeoJSONSource } from "maplibre-gl";
import { Protocol } from "pmtiles";
import { layers, namedFlavor } from "@protomaps/basemaps";

/*
 * Fond de carte AUTO-HÉBERGÉ (aucune clé, aucun fournisseur) : fichier Protomaps de la Côte d'Ivoire
 * servi par notre nginx sous /tuiles/ (voir deploy/fond-de-carte.sh et docs/FOND_DE_CARTE.md).
 * Tant que le fichier n'est pas installé sur le serveur : tuiles OpenStreetMap en secours
 * (ou VITE_TUILES_URL), pour ne jamais afficher une carte vide.
 */
const FOND_LOCAL = "/tuiles/cote-ivoire.pmtiles";
const TUILES_SECOURS = import.meta.env.VITE_TUILES_URL || "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATTRIBUTION = "© contributeurs OpenStreetMap";

let protocoleInscrit = false;
let styleEnCours: Promise<maplibregl.StyleSpecification> | null = null;

/** Le fichier existe vraiment (et ce n'est pas la page HTML renvoyée par défaut). */
async function fondLocalPresent(): Promise<boolean> {
  try {
    const r = await fetch(FOND_LOCAL, { method: "HEAD" });
    return r.ok && !(r.headers.get("content-type") ?? "").includes("text/html");
  } catch {
    return false;
  }
}

/** Style de la carte, calculé une fois par page. */
export function styleCarte(): Promise<maplibregl.StyleSpecification> {
  styleEnCours ??= fondLocalPresent().then((present): maplibregl.StyleSpecification => {
    const tuiles = `${location.origin}/tuiles`;
    if (present) {
      if (!protocoleInscrit) { maplibregl.addProtocol("pmtiles", new Protocol().tile); protocoleInscrit = true; }
      return {
        version: 8,
        glyphs: `${tuiles}/fonts/{fontstack}/{range}.pbf`,
        sprite: `${tuiles}/sprites/v4/light`,
        sources: { protomaps: { type: "vector", url: `pmtiles://${location.origin}${FOND_LOCAL}`, attribution: ATTRIBUTION } },
        layers: layers("protomaps", namedFlavor("light"), { lang: "fr" }),
      };
    }
    return {
      version: 8,
      sources: { fond: { type: "raster", tiles: [TUILES_SECOURS], tileSize: 256, attribution: ATTRIBUTION } },
      layers: [{ id: "fond", type: "raster", source: "fond" }],
    };
  });
  return styleEnCours;
}

interface Props { biens?: GeoJSON.FeatureCollection; zones?: GeoJSON.FeatureCollection; centre?: [number, number]; zoom?: number; hauteur?: string }

export default function CarteBiens({ biens, zones, centre = [-4.0083, 5.36], zoom = 11, hauteur = "70vh" }: Props) {
  const el = useRef<HTMLDivElement>(null);
  const carte = useRef<maplibregl.Map | null>(null);

  useEffect(() => {
    let annule = false;
    let m: maplibregl.Map | null = null;
    styleCarte().then((style) => {
      if (annule || !el.current) return;
      m = creer(el.current, style);
      carte.current = m;
      majDonnees.current();
    });
    return () => { annule = true; m?.remove(); carte.current = null; };
    // La carte est créée une fois ; les données sont mises à jour ci-dessous
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function creer(conteneur: HTMLDivElement, style: maplibregl.StyleSpecification) {
    const m = new maplibregl.Map({ container: conteneur, style, center: centre, zoom });
    m.addControl(new maplibregl.NavigationControl(), "top-right");
    m.addControl(new maplibregl.ScaleControl({ unit: "metric" }));
    m.on("load", () => {
      m.addSource("zones", { type: "geojson", data: zones ?? { type: "FeatureCollection", features: [] } });
      m.addLayer({ id: "zones", type: "fill", source: "zones", paint: { "fill-color": ["match", ["get", "type"], "zone_inondable", "#0ea5e9", "zone_non_aedificandi", "#ef4444", "#6366f1"], "fill-opacity": 0.18 } });
      m.addLayer({ id: "zones-bord", type: "line", source: "zones", paint: { "line-color": "#4f46e5", "line-width": 1 } });
      m.addSource("biens", { type: "geojson", data: biens ?? { type: "FeatureCollection", features: [] }, cluster: true, clusterRadius: 40 });
      m.addLayer({ id: "groupes", type: "circle", source: "biens", filter: ["has", "point_count"], paint: { "circle-color": "#4f46e5", "circle-radius": 18, "circle-opacity": 0.85 } });
      // chiffre des groupes : seulement avec les polices du fond local (sans elles, MapLibre refuse la couche)
      if (style.glyphs) m.addLayer({ id: "groupes-nb", type: "symbol", source: "biens", filter: ["has", "point_count"], layout: { "text-field": ["get", "point_count_abbreviated"], "text-size": 12, "text-font": ["Noto Sans Medium"] }, paint: { "text-color": "#fff" } });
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
      majDonnees.current();
    });
    return m;
  }

  // Données à jour même si elles arrivent avant la création (asynchrone) de la carte
  const majDonnees = useRef(() => {});
  majDonnees.current = () => {
    const m = carte.current;
    if (!m) return;
    const maj = () => {
      if (biens) (m.getSource("biens") as GeoJSONSource | undefined)?.setData(biens);
      if (zones) (m.getSource("zones") as GeoJSONSource | undefined)?.setData(zones);
    };
    if (m.getSource("biens")) maj();
  };
  useEffect(() => { majDonnees.current(); }, [biens, zones]);

  return <div ref={el} style={{ height: hauteur }} className="w-full overflow-hidden rounded-2xl border border-stone-200" />;
}
