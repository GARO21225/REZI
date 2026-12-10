import { useState } from "react";
import { api, montant } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useApi } from "../lib/useApi";
import { useEnvoi } from "../lib/useEnvoi";
import { Bouton, Carte, Champ, Etat, Indicateur, classeSaisie } from "../components/ui";

interface Tdb {
  prospects: number; prospects_qualifies: number; visites_programmees: number; visites_realisees: number;
  offres_en_cours: number; transactions_en_cours: number; transactions_finalisees: number; affaires_gagnees: number;
  chiffre_affaires_commissions: number; volume_affaires: number; taux_conversion_pct: number | null; relances_en_retard: number;
  agents: { user_id: number; nom: string; leads: number; visites_realisees: number; affaires_gagnees: number; commissions: number }[];
}

export function TableauDeBord() {
  const { organisation } = useAuth();
  const { donnees, erreur, chargement } = useApi<Tdb>(organisation ? `/crm/${organisation.id}/tableau-de-bord` : null);
  if (!organisation) return <CreerOrganisation />;
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Tableau de bord</h1>
        <p className="text-sm text-stone-500">{organisation.nom} — indicateurs calculés sur vos données réelles</p>
      </div>
      <Etat chargement={chargement} erreur={erreur}>
        {donnees && (
          <>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Indicateur libelle="Prospects actifs" valeur={donnees.prospects} />
              <Indicateur libelle="Prospects qualifiés" valeur={donnees.prospects_qualifies} />
              <Indicateur libelle="Visites programmées" valeur={donnees.visites_programmees} />
              <Indicateur libelle="Visites réalisées" valeur={donnees.visites_realisees} />
              <Indicateur libelle="Offres en cours" valeur={donnees.offres_en_cours} />
              <Indicateur libelle="Transactions en cours" valeur={donnees.transactions_en_cours} />
              <Indicateur libelle="Transactions finalisées" valeur={donnees.transactions_finalisees} aide={`${donnees.affaires_gagnees} affaire(s) gagnée(s) au CRM`} />
              <Indicateur libelle="Taux de conversion" valeur={donnees.taux_conversion_pct == null ? "—" : `${donnees.taux_conversion_pct} %`} />
            </div>
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              <Carte titre="Chiffre d'affaires" className="lg:col-span-1">
                <p className="text-3xl font-semibold tabular-nums">{montant(donnees.chiffre_affaires_commissions)}</p>
                <p className="mt-1 text-sm text-stone-500">commissions · volume d'affaires {montant(donnees.volume_affaires)}</p>
                {donnees.relances_en_retard > 0 && <p className="mt-4 rounded-xl bg-amber-50 p-3 text-sm text-amber-800">{donnees.relances_en_retard} relance(s) en retard</p>}
              </Carte>
              <Carte titre="Performance des agents" className="lg:col-span-2">
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead className="text-left text-xs uppercase text-stone-500">
                      <tr><th className="py-2">Agent</th><th>Prospects</th><th>Visites</th><th>Affaires</th><th className="text-right">Commissions</th></tr>
                    </thead>
                    <tbody className="divide-y divide-stone-100">
                      {donnees.agents.map((a) => (
                        <tr key={a.user_id}><td className="py-2 font-medium">{a.nom}</td><td>{a.leads}</td><td>{a.visites_realisees}</td>
                          <td>{a.affaires_gagnees}</td><td className="text-right tabular-nums">{montant(a.commissions)}</td></tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Carte>
            </div>
          </>
        )}
      </Etat>
    </div>
  );
}

function CreerOrganisation() {
  const [nom, setNom] = useState("");
  const [type, setType] = useState("agence");
  const [erreur, setErreur] = useState<string | null>(null);
  const { envoi, lancer } = useEnvoi();
  const creer = (e: React.FormEvent) => {
    e.preventDefault();
    lancer(async (cle) => {
      try { await api("/organisations/", { method: "POST", cle, json: { nom, type } }); window.location.reload(); }
      catch (err) { setErreur((err as Error).message); }
    });
  };
  return (
    <Carte titre="Créer votre organisation" className="mx-auto max-w-lg">
      <p className="mb-4 text-sm text-stone-600">Agence, promoteur, syndic, étude notariale… Vous pourrez ensuite inviter vos agents.</p>
      <form onSubmit={creer} className="space-y-3">
        <Champ libelle="Nom"><input className={classeSaisie} required minLength={2} value={nom} onChange={(e) => setNom(e.target.value)} /></Champ>
        <Champ libelle="Type">
          <select className={classeSaisie} value={type} onChange={(e) => setType(e.target.value)}>
            {["agence", "promoteur", "syndic", "gestionnaire", "independant", "notaire", "geometre", "expert", "banque"].map((t) => <option key={t}>{t}</option>)}
          </select>
        </Champ>
        {erreur && <p role="alert" className="text-sm text-rose-700">{erreur}</p>}
        <Bouton type="submit" disabled={envoi}>{envoi ? "Création…" : "Créer"}</Bouton>
      </form>
    </Carte>
  );
}
