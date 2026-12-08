import type { ReactNode } from "react";

export function Carte({ titre, action, children, className = "" }: { titre?: ReactNode; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-2xl border border-slate-200 bg-white p-5 shadow-sm ${className}`}>
      {(titre || action) && (
        <header className="mb-4 flex items-center justify-between gap-3">
          {titre && <h2 className="text-base font-semibold text-slate-800">{titre}</h2>}
          {action}
        </header>
      )}
      {children}
    </section>
  );
}

export function Indicateur({ libelle, valeur, aide }: { libelle: string; valeur: ReactNode; aide?: string }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm" title={aide}>
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{libelle}</p>
      <p className="mt-2 text-2xl font-semibold tabular-nums text-slate-900">{valeur}</p>
    </div>
  );
}

type Variante = "primaire" | "secondaire" | "danger";

/** Classes d'un bouton : aussi pour un lien qui en a l'apparence (jamais de bouton dans un lien). */
export function classesBouton(variante: Variante = "primaire") {
  const styles = {
    primaire: "bg-indigo-600 text-white shadow-sm shadow-indigo-600/20 hover:bg-indigo-700 focus-visible:ring-indigo-300",
    secondaire: "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 focus-visible:ring-slate-300",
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
      <span className="mb-1 block font-medium text-slate-700">{libelle}</span>
      {children}
    </label>
  );
}

export const classeSaisie = "w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm outline-none transition-[border-color,box-shadow] duration-150 ease-[var(--ease-out)] placeholder:text-slate-400 focus:border-indigo-500 focus:ring-4 focus:ring-indigo-100 disabled:bg-slate-50 disabled:text-slate-400";

/** Carte cliquable (lien vers une fiche) : relief au survol (souris seulement), appui visible. */
export const classeCarteLien = "rounded-2xl border border-slate-200 bg-white shadow-sm outline-none transition-[box-shadow,scale,border-color] duration-200 ease-[var(--ease-out)] hover:border-slate-300 hover:shadow-md active:scale-[0.99] focus-visible:ring-4 focus-visible:ring-indigo-200";

export function Badge({ children, ton = "gris" }: { children: ReactNode; ton?: "gris" | "vert" | "ambre" | "rouge" | "indigo" }) {
  const t = { gris: "bg-slate-100 text-slate-700", vert: "bg-emerald-100 text-emerald-800", ambre: "bg-amber-100 text-amber-800",
    rouge: "bg-rose-100 text-rose-800", indigo: "bg-indigo-100 text-indigo-800" }[ton];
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
    <div className="rounded-2xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500">Aucune donnée pour le moment.</div>
  );
  return <>{children}</>;
}
