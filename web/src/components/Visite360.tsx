import { useEffect, useRef, useState } from "react";
import "pannellum/build/pannellum.css";
import "pannellum/build/pannellum.js";
import { champMaximal, dimensionsAffichables, geometriePanorama, type GeometriePanorama } from "../lib/panorama";

interface Viewer {
  destroy: () => void;
  on: (evt: string, f: (e: MouseEvent) => void) => void;
  mouseEventToCoords: (e: MouseEvent) => [number, number];
}
declare global {
  interface Window { pannellum: { viewer: (el: HTMLElement, cfg: Record<string, unknown>) => Viewer } }
}

export interface Lien { vers: number; yaw: number; pitch: number; texte?: string | null }
export interface Scene { id: number; url: string; piece?: string | null; liens?: Lien[] | null }

/** Taille maximale d'image que la carte graphique de l'appareil sait afficher. */
function tailleTextureMax(): number {
  try {
    const gl = document.createElement("canvas").getContext("webgl");
    return Math.min(Number(gl?.getParameter(gl.MAX_TEXTURE_SIZE)) || 4096, 8192);
  } catch {
    return 4096;
  }
}

/** Charge l'image, la réduit si besoin et renvoie l'adresse à afficher avec sa géométrie. */
async function preparer(url: string): Promise<{ src: string; geo: GeometriePanorama; liberer?: () => void }> {
  const img = new Image();
  img.crossOrigin = "anonymous";
  img.src = url;
  await img.decode();
  const geo = geometriePanorama(img.naturalWidth, img.naturalHeight);
  const d = dimensionsAffichables(img.naturalWidth, img.naturalHeight, tailleTextureMax());
  if (!d.reduite) return { src: url, geo };
  const c = document.createElement("canvas");
  c.width = d.largeur;
  c.height = d.hauteur;
  c.getContext("2d")!.drawImage(img, 0, 0, d.largeur, d.hauteur);
  const blob: Blob = await new Promise((ok, ko) => c.toBlob((b) => (b ? ok(b) : ko(new Error("réduction"))), "image/jpeg", 0.9));
  const src = URL.createObjectURL(blob);
  return { src, geo, liberer: () => URL.revokeObjectURL(src) };
}

export const nomPiece = (s?: Scene, i = 0) => s?.piece || `Pièce ${i + 1}`;

/**
 * Visite immersive (Pannellum) : une ou plusieurs pièces. Chaque pièce est une photo 360° complète
 * ou un panorama de téléphone (affiché sur l'angle qu'il couvre). On passe d'une pièce à l'autre par
 * les flèches placées dans l'image ou par la barre des pièces.
 * En mode édition, un clic (sans glisser) dans l'image renvoie la position visée (onPlacer).
 */
export default function Visite360({ scenes, titre, depart, onPlacer, onScene }: {
  scenes: Scene[]; titre?: string; depart?: number;
  onPlacer?: (pos: { yaw: number; pitch: number }, scene: Scene) => void; onScene?: (id: number) => void;
}) {
  const el = useRef<HTMLDivElement>(null);
  const [courante, setCourante] = useState<number | undefined>(depart ?? scenes[0]?.id);
  const [geo, setGeo] = useState<GeometriePanorama | null>(null);
  const [erreur, setErreur] = useState(false);
  const scene = scenes.find((s) => s.id === courante) ?? scenes[0];
  const index = scene ? scenes.indexOf(scene) : 0;
  const aller = (id: number) => { setCourante(id); onScene?.(id); };
  const allerRef = useRef(aller);
  allerRef.current = aller;
  const placerRef = useRef(onPlacer);
  placerRef.current = onPlacer;
  const cleLiens = JSON.stringify(scene?.liens ?? []);
  const cleNoms = scenes.map((s) => `${s.id}:${s.piece ?? ""}`).join("|");

  useEffect(() => { if (depart !== undefined) setCourante(depart); }, [depart]);

  useEffect(() => {
    if (!scene) return;
    let viewer: Viewer | null = null;
    let liberer: (() => void) | undefined;
    let annule = false;
    setErreur(false);
    preparer(scene.url).then((p) => {
      liberer = p.liberer;
      if (annule || !el.current) return;
      setGeo(p.geo);
      const g = p.geo;
      const champ = champMaximal(g, el.current.clientWidth / Math.max(1, el.current.clientHeight));
      const noms = new Map(scenes.map((s, i) => [s.id, nomPiece(s, i)]));
      viewer = window.pannellum.viewer(el.current, {
        type: "equirectangular", panorama: p.src, autoLoad: true, showZoomCtrl: true, compass: false,
        title: scenes.length > 1 ? `${titre ?? ""} — ${nomPiece(scene, index)}` : titre,
        haov: g.haov, vaov: g.vaov, vOffset: 0, minPitch: g.minPitch, maxPitch: g.maxPitch,
        ...(g.minYaw !== undefined ? { minYaw: g.minYaw, maxYaw: g.maxYaw } : {}),
        // panorama de téléphone : champ limité pour ne jamais sortir de la bande photographiée
        hfov: g.complet ? 100 : champ, maxHfov: champ, minHfov: Math.min(30, champ),
        autoRotate: !placerRef.current && scenes.length === 1 && (g.complet || g.haov === 360) ? -2 : 0,
        hotSpots: (scene.liens ?? []).filter((l) => noms.has(l.vers)).map((l) => ({
          pitch: l.pitch, yaw: l.yaw, type: "info", cssClass: "rezi-passage",
          text: `Aller : ${l.texte || noms.get(l.vers)}`,
          clickHandlerFunc: () => allerRef.current(l.vers),
        })),
        strings: { loadButtonLabel: "Charger la visite", loadingLabel: "Chargement…" },
      });
      if (placerRef.current) {
        let appui: [number, number] | null = null;
        viewer.on("mousedown", (e) => { appui = [e.clientX, e.clientY]; });
        viewer.on("mouseup", (e) => {
          if (!appui || Math.hypot(e.clientX - appui[0], e.clientY - appui[1]) > 6 || !viewer) return;   // glisser ≠ clic
          const [pitch, yaw] = viewer.mouseEventToCoords(e);
          placerRef.current?.({ pitch: Math.round(pitch * 10) / 10, yaw: Math.round((((yaw + 540) % 360) - 180) * 10) / 10 }, scene);
        });
      }
    }).catch(() => !annule && setErreur(true));
    return () => { annule = true; viewer?.destroy(); liberer?.(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scene?.id, scene?.url, cleLiens, cleNoms, titre]);

  if (!scene) return null;
  return (
    <div>
      {/* hauteur portée par l'enveloppe : la feuille de style de la visionneuse impose height: 100% à son élément */}
      <div className="h-[55vh] min-h-72 w-full overflow-hidden rounded-2xl">
        {erreur ? <p className="grid h-full place-items-center bg-white/5 p-6 text-sm">La visite n'a pas pu être chargée.</p>
          : <div ref={el} key={scene.id} className="h-full w-full" />}
      </div>
      {scenes.length > 1 && (
        <nav aria-label="Pièces de la visite" className="mt-3 flex gap-2 overflow-x-auto pb-1">
          {scenes.map((s, i) => (
            <button key={s.id} onClick={() => aller(s.id)} aria-current={s.id === scene.id}
              className={`min-h-11 shrink-0 rounded-full border px-4 text-sm transition ${s.id === scene.id ? "border-current font-semibold" : "border-current/30 opacity-70 hover:opacity-100"}`}>
              {nomPiece(s, i)}
            </button>
          ))}
        </nav>
      )}
      {geo && !geo.complet && (
        <p className="mt-2 text-xs opacity-70">
          Panorama sur {geo.haov}° — faites glisser pour regarder autour.
          {geo.haov < 360 ? " Pour une immersion complète (plafond et sol compris), utilisez une photo 360° (format 2:1)." : ""}
        </p>
      )}
    </div>
  );
}
