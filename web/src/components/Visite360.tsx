import { useEffect, useRef, useState } from "react";
import "pannellum/build/pannellum.css";
import "pannellum/build/pannellum.js";
import { champMaximal, dimensionsAffichables, geometriePanorama, type GeometriePanorama } from "../lib/panorama";

declare global {
  interface Window { pannellum: { viewer: (el: HTMLElement, cfg: Record<string, unknown>) => { destroy: () => void } } }
}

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

/**
 * Visite 360° : photo sphérique complète (caméra 360°, « Photo Sphere ») ou panorama de téléphone,
 * affiché sur l'angle qu'il couvre réellement (pas d'étirement sur toute la sphère).
 */
export default function Visite360({ image, titre }: { image: string; titre?: string }) {
  const el = useRef<HTMLDivElement>(null);
  const [geo, setGeo] = useState<GeometriePanorama | null>(null);
  const [erreur, setErreur] = useState(false);
  useEffect(() => {
    let viewer: { destroy: () => void } | null = null;
    let liberer: (() => void) | undefined;
    let annule = false;
    preparer(image).then((p) => {
      liberer = p.liberer;
      if (annule || !el.current) return;
      setGeo(p.geo);
      const g = p.geo;
      const champ = champMaximal(g, el.current.clientWidth / Math.max(1, el.current.clientHeight));
      viewer = window.pannellum.viewer(el.current, {
        type: "equirectangular", panorama: p.src, autoLoad: true, title: titre, showZoomCtrl: true, compass: false,
        haov: g.haov, vaov: g.vaov, vOffset: 0, minPitch: g.minPitch, maxPitch: g.maxPitch,
        ...(g.minYaw !== undefined ? { minYaw: g.minYaw, maxYaw: g.maxYaw } : {}),
        // panorama de téléphone : champ limité pour ne jamais sortir de la bande photographiée
        hfov: g.complet ? 100 : champ, maxHfov: champ, minHfov: Math.min(30, champ),
        autoRotate: g.complet || g.haov === 360 ? -2 : 0,
        strings: { loadButtonLabel: "Charger la visite", loadingLabel: "Chargement…" },
      });
    }).catch(() => !annule && setErreur(true));
    return () => { annule = true; viewer?.destroy(); liberer?.(); };
  }, [image, titre]);
  if (erreur) return <p className="rounded-2xl bg-white/5 p-6 text-sm">La visite n'a pas pu être chargée.</p>;
  return (
    <div>
      {/* hauteur portée par l'enveloppe : la feuille de style de la visionneuse impose height: 100% à son élément */}
      <div className="h-[55vh] min-h-72 w-full overflow-hidden rounded-2xl">
        <div ref={el} className="h-full w-full" />
      </div>
      {geo && !geo.complet && (
        <p className="mt-2 text-xs opacity-70">
          Panorama sur {geo.haov}° — faites glisser pour regarder autour.
          {geo.haov < 360 ? " Pour une immersion complète (plafond et sol compris), utilisez une photo 360° (format 2:1)." : ""}
        </p>
      )}
    </div>
  );
}
