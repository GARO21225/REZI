import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, session } from "./api";
import type { Organisation, Utilisateur } from "./types";

interface Contexte {
  utilisateur: Utilisateur | null;
  organisations: Organisation[];
  organisation: Organisation | null;
  choisirOrganisation: (id: number) => void;
  connecter: (email: string, motDePasse: string) => Promise<void>;
  deconnecter: () => void;
  chargement: boolean;
}

const Auth = createContext<Contexte | null>(null);
const CLE_ORG = "rezi_pro_org";

export function FournisseurAuth({ children }: { children: ReactNode }) {
  const [utilisateur, setUtilisateur] = useState<Utilisateur | null>(null);
  const [organisations, setOrganisations] = useState<Organisation[]>([]);
  const [orgId, setOrgId] = useState<number | null>(() => Number(localStorage.getItem(CLE_ORG)) || null);
  const [chargement, setChargement] = useState(true);

  const charger = useCallback(async () => {
    if (!session.jeton()) { setChargement(false); return; }
    try {
      const [u, orgs] = await Promise.all([api<Utilisateur>("/auth/me"), api<Organisation[]>("/organisations/")]);
      setUtilisateur(u);
      setOrganisations(orgs);
    } catch {
      session.fermer();
      setUtilisateur(null);
    } finally {
      setChargement(false);
    }
  }, []);

  useEffect(() => {
    charger();
    const fin = () => { setUtilisateur(null); setOrganisations([]); };
    window.addEventListener("rezi:deconnexion", fin);
    return () => window.removeEventListener("rezi:deconnexion", fin);
  }, [charger]);

  const connecter = async (email: string, motDePasse: string) => {
    const corps = new URLSearchParams({ username: email, password: motDePasse });
    const r = await api<{ access_token: string }>("/auth/login", {
      method: "POST", body: corps, headers: { "Content-Type": "application/x-www-form-urlencoded" },
    });
    session.ouvrir(r.access_token);
    setChargement(true);
    await charger();
  };

  const deconnecter = () => { session.fermer(); setUtilisateur(null); setOrganisations([]); };
  const choisirOrganisation = (id: number) => { localStorage.setItem(CLE_ORG, String(id)); setOrgId(id); };
  const organisation = organisations.find((o) => o.id === orgId) ?? organisations[0] ?? null;

  return (
    <Auth.Provider value={{ utilisateur, organisations, organisation, choisirOrganisation, connecter, deconnecter, chargement }}>
      {children}
    </Auth.Provider>
  );
}

export function useAuth() {
  const c = useContext(Auth);
  if (!c) throw new Error("useAuth hors de FournisseurAuth");
  return c;
}
