import type { ReactNode } from "react";

export function Carte({ titre, action, children, className = "" }: { titre?: ReactNode; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-2xl border border-stone-200 bg-white p-5 shadow-sm ${className}`}>
      {(titre || action) && (
        <header className="mb-4 flex items-center justify-between gap-3">
          {titre && <h2 className="text-[15px] font-semibold tracking-tight text-encre-950">{titre}</h2>}
          {action}
        </header>
      )}
      {children}
    </section>
  );
}

export function Indicateur({ libelle, valeur, aide }: { libelle: string; valeur: ReactNode; aide?: string }) {
  return (
    <div className="relative overflow-hidden rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
      <span aria-hidden className="absolute left-4 top-0 h-[3px] w-8 rounded-b-full bg-ambre-400" />
      <p className="pt-1 text-[11px] font-semibold uppercase tracking-[0.12em] text-stone-500">{libelle}</p>
      <p className="mt-2 font-display text-[26px] font-semibold leading-none text-encre-950 [font-variant-numeric:lining-nums_tabular-nums]">{valeur}</p>
      {/* aide affichée (une infobulle title= est invisible sur téléphone) */}
      {aide && <p className="mt-2 text-xs text-stone-500">{aide}</p>}
    </div>
  );
}

type Variante = "primaire" | "secondaire" | "danger";

/** Classes d'un bouton : aussi pour un lien qui en a l'apparence (jamais de bouton dans un lien). */
export function classesBouton(variante: Variante = "primaire") {
  const styles = {
    primaire: "bg-encre-950 text-white shadow-sm shadow-encre-950/20 hover:bg-encre-800 focus-visible:ring-ambre-300",
    secondaire: "border border-stone-300 bg-white text-stone-700 hover:bg-stone-50 focus-visible:ring-stone-300",
    danger: "bg-rose-600 text-white hover:bg-rose-700 focus-visible:ring-rose-300",
  }[variante];
  // Retour immédiat à l'appui (scale 0.97), transitions limitées aux propriétés qui changent
  return `inline-flex min-h-10 shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-xl px-4 py-2 text-sm font-medium outline-none transition-[background-color,box-shadow,scale,opacity] duration-150 ease-[var(--ease-out)] active:scale-[0.97] focus-visible:ring-4 disabled:cursor-not-allowed disabled:opacity-50 disabled:active:scale-100 ${styles}`;
}

export function Bouton({ children, variante = "primaire", ...p }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variante?: Variante }) {
  return <button {...p} className={`${classesBouton(variante)} ${p.className ?? ""}`}>{children}</button>;
}

export function Champ({ libelle, children }: { libelle: string; children: ReactNode }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium text-stone-700">{libelle}</span>
      {children}
    </label>
  );
}

export const classeSaisie = "w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm outline-none transition-[border-color,box-shadow] duration-150 ease-[var(--ease-out)] placeholder:text-stone-400 focus:border-ambre-500 focus:ring-4 focus:ring-ambre-100 disabled:bg-stone-50 disabled:text-stone-400";

/** Carte cliquable (lien vers une fiche) : relief au survol (souris seulement), appui visible. */
export const classeCarteLien = "rounded-2xl border border-stone-200 bg-white shadow-sm outline-none transition-[box-shadow,scale,border-color] duration-200 ease-[var(--ease-out)] hover:border-stone-300 hover:shadow-md active:scale-[0.99] focus-visible:ring-4 focus-visible:ring-ambre-200";

export function Badge({ children, ton = "gris" }: { children: ReactNode; ton?: "gris" | "vert" | "ambre" | "rouge" | "encre" }) {
  const t = { gris: "bg-stone-100 text-stone-700", vert: "bg-emerald-100 text-emerald-800", ambre: "bg-amber-100 text-amber-800",
    rouge: "bg-rose-100 text-rose-800", encre: "bg-encre-950 text-ambre-200" }[ton];
  return <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${t}`}>{children}</span>;
}

export function Etat({ chargement, erreur, vide, children }: { chargement?: boolean; erreur?: string | null; vide?: boolean; children: ReactNode }) {
  if (erreur) return <p role="alert" className="rounded-xl bg-rose-50 p-4 text-sm text-rose-700">{erreur}</p>;
  if (chargement) return (
    <div aria-busy="true" aria-label="Chargement" className="grid grid-cols-1 gap-3 md:grid-cols-2">
      {[0, 1, 2, 3].map((i) => <div key={i} className="rezi-squelette h-24" />)}
    </div>
  );
  if (vide) return (
    <div className="rounded-2xl border border-dashed border-stone-300 p-8 text-center text-sm text-stone-500">Aucune donnée pour le moment.</div>
  );
  return <>{children}</>;
}
