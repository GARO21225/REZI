import { useEffect, useRef } from "react";
import "pannellum/build/pannellum.css";
import "pannellum/build/pannellum.js";

declare global {
  interface Window { pannellum: { viewer: (el: HTMLElement, cfg: Record<string, unknown>) => { destroy: () => void } } }
}

/** Visite 360° à partir d'une photo équirectangulaire (prise avec une caméra 360°). */
export default function Visite360({ image, titre }: { image: string; titre?: string }) {
  const el = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!el.current) return;
    const v = window.pannellum.viewer(el.current, { type: "equirectangular", panorama: image, autoLoad: true, title: titre,
      showZoomCtrl: true, compass: false, strings: { loadButtonLabel: "Charger la visite", loadingLabel: "Chargement…" } });
    return () => v.destroy();
  }, [image, titre]);
  return <div ref={el} className="h-[60vh] min-h-80 w-full overflow-hidden rounded-2xl" />;
}
