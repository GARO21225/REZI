import { useState } from "react";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useApi } from "../lib/useApi";
import { Badge, Bouton, Carte, Champ, Etat, classeSaisie } from "../components/ui";
import { useDialogue } from "../components/Dialogue";

interface Membre { id: number; user_id: number; nom: string; email: string; role: string; actif: boolean }

const ROLES: Record<string, string> = {
  responsable: "Responsable", administrateur: "Administrateur", agent: "Agent", lecteur: "Lecteur (consultation)",
};

export function Agence() {
  const { organisation, utilisateur } = useAuth();
  const { confirmer } = useDialogue();
  const membres = useApi<Membre[]>(organisation ? `/organisations/${organisation.id}/membres` : null);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("agent");
  const [message, setMessage] = useState<{ ok: boolean; texte: string } | null>(null);
  const [confirmation, setConfirmation] = useState("");

  if (!organisation) return <p className="text-sm text-stone-500">Aucune organisation : créez-la depuis le tableau de bord.</p>;
  const gere = organisation.mon_role === "responsable" || organisation.mon_role === "administrateur" || utilisateur?.role === "admin";
  const responsable = organisation.mon_role === "responsable" || utilisateur?.role === "admin";

  const agir = async (f: () => Promise<unknown>, ok: string) => {
    setMessage(null);
    try { await f(); setMessage({ ok: true, texte: ok }); membres.recharger(); }
    catch (e) { setMessage({ ok: false, texte: (e as Error).message }); }
  };
  const ajouter = (e: React.FormEvent) => {
    e.preventDefault();
    agir(() => api(`/organisations/${organisation.id}/membres`, { method: "POST", json: { email, role } }), `${email} ajouté`)
      .then(() => setEmail(""));
  };
  const supprimer = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const r = await api<{ message: string }>(`/organisations/${organisation.id}`, { method: "DELETE", json: { confirmation } });
      alert(r.message);
      window.location.href = `${import.meta.env.BASE_URL}`;
    } catch (err) { setMessage({ ok: false, texte: (err as Error).message }); }
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">{organisation.nom}</h1>
        <p className="text-sm text-stone-500">{organisation.type} · mon rôle : {ROLES[organisation.mon_role ?? ""] ?? organisation.mon_role}</p>
      </div>
      {message && <p role="status" className={`text-sm ${message.ok ? "text-emerald-700" : "text-rose-700"}`}>{message.texte}</p>}

      <Carte titre="Membres">
        <Etat chargement={membres.chargement} erreur={membres.erreur}>
          <ul className="divide-y divide-stone-100">
            {membres.donnees?.map((m) => (
              <li key={m.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
                <div className="min-w-0">
                  <p className="font-medium">{m.nom}</p>
                  <p className="truncate text-stone-500">{m.email}</p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge ton={m.actif ? "encre" : "gris"}>{ROLES[m.role] ?? m.role}{m.actif ? "" : " · retiré"}</Badge>
                  {gere && m.actif && m.user_id !== utilisateur?.id && (
                    <button className="min-h-11 px-2 text-rose-700 underline"
                      onClick={async () => (await confirmer({ titre: "Retirer ce membre ?", message: `${m.nom} n'aura plus accès aux données de l'organisation.`, danger: true, bouton: "Retirer" })) &&
                        agir(() => api(`/organisations/${organisation.id}/membres/${m.id}`, { method: "DELETE" }), `${m.nom} retiré`)}>
                      Retirer
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </Etat>
        {gere && (
          <form onSubmit={ajouter} className="mt-4 grid grid-cols-1 gap-3 border-t border-stone-100 pt-4 md:grid-cols-[1fr_auto_auto] md:items-end">
            <Champ libelle="E-mail d'un compte REZI existant">
              <input type="email" required className={classeSaisie} value={email} onChange={(e) => setEmail(e.target.value)} />
            </Champ>
            <Champ libelle="Rôle">
              <select className={classeSaisie} value={role} onChange={(e) => setRole(e.target.value)}>
                {Object.entries(ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </Champ>
            <Bouton type="submit">Ajouter</Bouton>
          </form>
        )}
      </Carte>

      {responsable && (
        <Carte titre="Supprimer l'organisation" className="border-rose-200">
          <p className="mb-3 text-sm text-stone-600">
            Sans aucune donnée (biens, clients, dossiers, baux…), l'organisation est effacée avec sa liste de membres.
            Si elle a des données, elle est <strong>fermée</strong> : elle disparaît pour tout le monde, mais ses données
            sont conservées (historique, acheteurs, locataires). Pour confirmer, saisissez son nom exact :
            <strong> {organisation.nom}</strong>
          </p>
          <form onSubmit={supprimer} className="flex flex-wrap items-end gap-3">
            <Champ libelle="Nom de l'organisation">
              <input className={`${classeSaisie} w-72 max-w-full`} value={confirmation} onChange={(e) => setConfirmation(e.target.value)} />
            </Champ>
            <Bouton type="submit" variante="danger" disabled={confirmation.trim() !== organisation.nom.trim()}>Supprimer</Bouton>
          </form>
        </Carte>
      )}
    </div>
  );
}
