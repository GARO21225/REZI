import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../lib/auth";

const ENTREES = [
  { to: "/", libelle: "Tableau de bord", court: "Accueil", icone: "◧" },
  { to: "/biens", libelle: "Biens", court: "Biens", icone: "⌂" },
  { to: "/crm", libelle: "CRM", court: "CRM", icone: "◎" },
  { to: "/transactions", libelle: "Transactions", court: "Ventes", icone: "⇄" },
  { to: "/locations", libelle: "Gestion locative", court: "Loyers", icone: "⌸" },
  { to: "/carte", libelle: "Carte", court: "Carte", icone: "⌖" },
  { to: "/patrimoine", libelle: "Patrimoine", court: "Parc", icone: "▦" },
  { to: "/agence", libelle: "Agence et membres", court: "Agence", icone: "⚙", mobile: false },
];

export function Layout() {
  const { utilisateur, organisations, organisation, choisirOrganisation, deconnecter } = useAuth();
  const { pathname } = useLocation();
  const lien = ({ isActive }: { isActive: boolean }) =>
    `flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium outline-none transition-[background-color,color] duration-150 focus-visible:ring-2 focus-visible:ring-indigo-400 ${isActive ? "bg-white/10 text-white" : "text-slate-300 hover:bg-white/5 hover:text-white"}`;
  return (
    <div className="flex min-h-screen">
      {/* Bureau et tablette : barre latérale (repliée en icônes sur tablette en portrait) */}
      <aside className="sticky top-0 hidden h-screen w-20 shrink-0 flex-col bg-slate-900 p-3 md:flex lg:w-64">
        <div className="mb-6 flex items-center gap-2 px-2 py-3">
          <span className="grid h-9 w-9 place-items-center rounded-xl bg-indigo-500 font-serif text-lg font-bold text-white">R</span>
          <span className="hidden text-lg font-semibold tracking-wide text-white lg:inline">REZI Pro</span>
        </div>
        <nav className="flex flex-1 flex-col gap-1" aria-label="Navigation principale">
          {ENTREES.map((e) => (
            <NavLink key={e.to} to={e.to} end={e.to === "/"} className={lien} title={e.libelle}>
              <span aria-hidden className="w-5 text-center text-lg">{e.icone}</span>
              <span className="hidden lg:inline">{e.libelle}</span>
            </NavLink>
          ))}
        </nav>
        <div className="hidden border-t border-white/10 pt-3 text-xs text-slate-400 lg:block">
          <p className="truncate text-slate-200">{utilisateur?.prenom} {utilisateur?.nom}</p>
          <button onClick={deconnecter} className="mt-1 text-slate-400 hover:text-white">Se déconnecter</button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-slate-200 bg-white/90 px-4 py-3 backdrop-blur md:px-8">
          <span className="shrink-0 whitespace-nowrap font-semibold md:hidden">REZI Pro</span>
          {organisations.length > 0 ? (
            <select aria-label="Organisation" value={organisation?.id} onChange={(e) => choisirOrganisation(Number(e.target.value))}
              className="max-w-[60vw] rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-sm">
              {organisations.map((o) => <option key={o.id} value={o.id}>{o.nom}</option>)}
            </select>
          ) : <span className="text-sm text-slate-500">Aucune organisation</span>}
          <div className="flex items-center gap-3 md:hidden">
            {organisations.length > 0 && <NavLink to="/agence" aria-label="Agence et membres" className="text-lg text-slate-600">⚙</NavLink>}
            <button onClick={deconnecter} className="text-sm text-slate-500 hover:text-slate-900">Quitter</button>
          </div>
        </header>
        <main className="flex-1 px-4 pb-24 pt-6 md:px-8 md:pb-10">
          {/* clé = adresse : la page qui arrive apparaît en fondu (180 ms) */}
          <div key={pathname} className="rezi-page"><Outlet /></div>
        </main>
      </div>

      {/* Mobile : barre d'onglets en bas */}
      <nav className="fixed inset-x-0 bottom-0 z-20 grid grid-cols-7 border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] md:hidden" aria-label="Navigation">
        {ENTREES.filter((e) => e.mobile !== false).map((e) => (
          <NavLink key={e.to} to={e.to} end={e.to === "/"}
            className={({ isActive }) => `flex flex-col items-center gap-0.5 py-2 text-[10px] ${isActive ? "text-indigo-600" : "text-slate-500"}`}>
            <span aria-hidden className="text-lg leading-none">{e.icone}</span>{e.court}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
