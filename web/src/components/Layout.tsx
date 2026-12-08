import * as Tooltip from "@radix-ui/react-tooltip";
import {
  ArrowLeftRight, Building2, Contact, KeyRound, LayoutDashboard, LogOut, Map, Settings2, Warehouse, type LucideIcon,
} from "lucide-react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../lib/auth";

const ENTREES: { to: string; libelle: string; court: string; icone: LucideIcon; mobile?: boolean }[] = [
  { to: "/", libelle: "Tableau de bord", court: "Accueil", icone: LayoutDashboard },
  { to: "/biens", libelle: "Biens", court: "Biens", icone: Building2 },
  { to: "/crm", libelle: "Clients et prospects", court: "CRM", icone: Contact },
  { to: "/transactions", libelle: "Transactions", court: "Ventes", icone: ArrowLeftRight },
  { to: "/locations", libelle: "Gestion locative", court: "Loyers", icone: KeyRound },
  { to: "/carte", libelle: "Carte", court: "Carte", icone: Map },
  { to: "/patrimoine", libelle: "Patrimoine", court: "Parc", icone: Warehouse },
  { to: "/agence", libelle: "Agence et membres", court: "Agence", icone: Settings2, mobile: false },
];

/** Marque REZI : le carré d'or du site public, mot en Playfair. */
function Marque({ compact = false }: { compact?: boolean }) {
  return (
    <span className="flex items-center gap-2.5">
      <span className="grid h-9 w-9 shrink-0 place-items-center rounded-[10px] bg-ambre-400 font-display text-lg font-bold text-encre-950 shadow-[inset_0_-2px_0_rgba(0,0,0,.15)]">R</span>
      {!compact && (
        <span className="leading-none">
          <span className="block font-display text-[19px] font-semibold tracking-[0.04em] text-white">REZI</span>
          <span className="mt-1 block text-[10px] font-medium uppercase tracking-[0.28em] text-ambre-300/80">Espace pro</span>
        </span>
      )}
    </span>
  );
}

export function Layout() {
  const { utilisateur, organisations, organisation, choisirOrganisation, deconnecter } = useAuth();
  const { pathname } = useLocation();
  // Classe calculée ici (et non par la fonction className de NavLink) : Tooltip.Trigger asChild fusionne
  // className comme du texte et transformait la fonction en nom de classe (aucun style appliqué).
  const estActif = (to: string) => (to === "/" ? pathname === "/" : pathname === to || pathname.startsWith(to + "/"));
  const lien = (isActive: boolean) =>
    `group relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ambre-400 justify-center lg:justify-start ${
      isActive ? "bg-white/[0.07] text-white" : "text-encre-400 hover:bg-white/[0.04] hover:text-stone-100"}`;
  return (
    <Tooltip.Provider delayDuration={300} skipDelayDuration={200}>
      <div className="flex min-h-screen">
        {/* Bureau et tablette : barre latérale encre, motif de courbes de niveau (repliée en icônes sur tablette) */}
        <aside className="rezi-relief sticky top-0 hidden h-screen w-[76px] shrink-0 flex-col bg-encre-950 px-3 py-4 md:flex lg:w-64">
          <div className="mb-8 px-2"><span className="hidden lg:block"><Marque /></span><span className="lg:hidden"><Marque compact /></span></div>
          <nav className="flex flex-1 flex-col gap-0.5" aria-label="Navigation principale">
            {ENTREES.map((e) => (
              <Tooltip.Root key={e.to}>
                <Tooltip.Trigger asChild>
                  <NavLink to={e.to} end={e.to === "/"} className={lien(estActif(e.to))} aria-label={e.libelle}
                    aria-current={estActif(e.to) ? "page" : undefined}>
                    {/* repère d'or sur l'entrée active */}
                    <span aria-hidden className={`absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-r-full bg-ambre-400 transition-[opacity,scale] duration-200 ease-[var(--ease-out)] ${estActif(e.to) ? "opacity-100" : "scale-y-0 opacity-0"}`} />
                    <e.icone size={19} strokeWidth={1.75} className={estActif(e.to) ? "text-ambre-400" : ""} aria-hidden />
                    <span className="hidden lg:inline">{e.libelle}</span>
                  </NavLink>
                </Tooltip.Trigger>
                <Tooltip.Portal>
                  {/* infobulle seulement quand la barre est repliée (tablette) */}
                  <Tooltip.Content side="right" sideOffset={10} className="rezi-bulle z-50 rounded-md bg-encre-900 px-2.5 py-1.5 text-xs font-medium text-white shadow-lg lg:hidden">
                    {e.libelle}
                  </Tooltip.Content>
                </Tooltip.Portal>
              </Tooltip.Root>
            ))}
          </nav>
          <div className="border-t border-white/[0.08] pt-4">
            <div className="hidden px-2 lg:block">
              <p className="truncate text-sm font-medium text-stone-100">{utilisateur?.prenom} {utilisateur?.nom}</p>
              {/* signature cartographique : Abidjan */}
              <p className="mt-0.5 font-mono text-[10px] tracking-wider text-encre-400">5°20′N · 4°01′O</p>
            </div>
            <button onClick={deconnecter} aria-label="Se déconnecter"
              className="mt-2 flex w-full items-center justify-center gap-2 rounded-lg px-3 py-2 text-xs text-encre-400 outline-none transition-colors hover:bg-white/[0.04] hover:text-white focus-visible:ring-2 focus-visible:ring-ambre-400 lg:justify-start">
              <LogOut size={15} aria-hidden /><span className="hidden lg:inline">Se déconnecter</span>
            </button>
          </div>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-stone-200/80 bg-papier/85 px-4 py-3 backdrop-blur md:px-8">
            <span className="shrink-0 md:hidden"><span className="flex items-center gap-2"><span className="grid h-8 w-8 place-items-center rounded-lg bg-ambre-400 font-display font-bold text-encre-950">R</span><span className="font-display text-lg font-semibold">REZI</span></span></span>
            {organisations.length > 0 ? (
              <select aria-label="Organisation" value={organisation?.id} onChange={(e) => choisirOrganisation(Number(e.target.value))}
                className="max-w-[55vw] rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-sm outline-none transition-[border-color,box-shadow] focus:border-ambre-500 focus:ring-4 focus:ring-ambre-100">
                {organisations.map((o) => <option key={o.id} value={o.id}>{o.nom}</option>)}
              </select>
            ) : <span className="text-sm text-stone-500">Aucune organisation</span>}
            <div className="flex items-center gap-1 md:hidden">
              {organisations.length > 0 && (
                <NavLink to="/agence" aria-label="Agence et membres" className="grid h-10 w-10 place-items-center rounded-lg text-stone-600 hover:bg-stone-200/60">
                  <Settings2 size={19} aria-hidden />
                </NavLink>
              )}
              <button onClick={deconnecter} aria-label="Se déconnecter" className="grid h-10 w-10 place-items-center rounded-lg text-stone-600 hover:bg-stone-200/60">
                <LogOut size={18} aria-hidden />
              </button>
            </div>
          </header>
          <main className="flex-1 px-4 pb-24 pt-6 md:px-8 md:pb-10">
            {/* clé = adresse : la page qui arrive apparaît en fondu (180 ms) */}
            <div key={pathname} className="rezi-page"><Outlet /></div>
          </main>
        </div>

        {/* Mobile : barre d'onglets en bas */}
        <nav className="fixed inset-x-0 bottom-0 z-20 grid grid-cols-7 border-t border-stone-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden" aria-label="Navigation">
          {ENTREES.filter((e) => e.mobile !== false).map((e) => (
            <NavLink key={e.to} to={e.to} end={e.to === "/"}
              className={({ isActive }) => `flex flex-col items-center gap-1 py-2 text-[10px] font-medium transition-colors ${isActive ? "text-encre-950" : "text-stone-500"}`}>
              {({ isActive }) => (
                <>
                  <e.icone size={20} strokeWidth={isActive ? 2.1 : 1.75} className={isActive ? "text-ambre-500" : ""} aria-hidden />
                  {e.court}
                </>
              )}
            </NavLink>
          ))}
        </nav>
      </div>
    </Tooltip.Provider>
  );
}
