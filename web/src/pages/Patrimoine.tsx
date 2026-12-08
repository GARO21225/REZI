import { lazy, Suspense, useState } from "react";
import { montant } from "../lib/api";
import { useApi } from "../lib/useApi";
import { Badge, Carte, Champ, Etat, Indicateur, classeSaisie } from "../components/ui";

const Visionneuse3D = lazy(() => import("../components/Visionneuse3D"));

interface Equipement { id: number; nom: string; categorie: string; etat: string; garantie_active?: boolean }
interface Jumeau {
  id: number; nom: string; modele_3d_url?: string; niveaux: { id: number; numero: number; nom?: string }[];
  lots: { id: number; reference: string; niveau_id?: number }[];
  equipements_par_emplacement: Record<string, Equipement[]>;
  interventions_en_cours: { id: number; titre: string; priorite: string; statut: string }[];
  indicateurs: { equipements: number; a_surveiller: number; defaillants: number; garanties_expirees: number; interventions_en_cours: number; urgentes: number; cout_maintenance_annee: number };
}

const tonEtat = (e: string) => (e === "bon" ? "vert" : e === "a_surveiller" ? "ambre" : "rouge");

export function Patrimoine() {
  const [id, setId] = useState(() => localStorage.getItem("rezi_batiment") ?? "");
  const { donnees: j, erreur, chargement } = useApi<Jumeau>(id ? `/patrimoine/batiments/${id}/jumeau` : null);
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-2xl font-semibold">Patrimoine — jumeau numérique</h1>
        <Champ libelle="N° du bâtiment"><input className={`${classeSaisie} w-32`} inputMode="numeric" value={id}
          onChange={(e) => { setId(e.target.value); localStorage.setItem("rezi_batiment", e.target.value); }} /></Champ>
      </div>
      {!id ? <p className="text-sm text-slate-500">Indiquez le numéro d'un bâtiment que vous gérez.</p> : (
        <Etat chargement={chargement} erreur={erreur}>
          {j && (
            <>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                <Indicateur libelle="Équipements" valeur={j.indicateurs.equipements} />
                <Indicateur libelle="À surveiller / défaillants" valeur={`${j.indicateurs.a_surveiller} / ${j.indicateurs.defaillants}`} />
                <Indicateur libelle="Interventions en cours" valeur={`${j.indicateurs.interventions_en_cours} (${j.indicateurs.urgentes} urgentes)`} />
                <Indicateur libelle="Maintenance cette année" valeur={montant(j.indicateurs.cout_maintenance_annee)} />
              </div>
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <Carte titre={`Modèle 3D — ${j.nom}`}>
                  {j.modele_3d_url ? <div className="h-96"><Suspense fallback={<p className="text-sm">Chargement…</p>}><Visionneuse3D url={j.modele_3d_url} /></Suspense></div>
                    : <p className="text-sm text-slate-500">Aucun modèle 3D fourni pour ce bâtiment (format GLB/glTF, issu d'un relevé ou d'une maquette).</p>}
                </Carte>
                <Carte titre="Interventions en cours">
                  {j.interventions_en_cours.length === 0 ? <p className="text-sm text-slate-500">Aucune.</p> :
                    <ul className="divide-y divide-slate-100 text-sm">{j.interventions_en_cours.map((i) => (
                      <li key={i.id} className="flex justify-between py-2"><span>{i.titre}</span><span className="flex gap-1"><Badge ton={i.priorite === "urgente" ? "rouge" : "ambre"}>{i.priorite}</Badge><Badge>{i.statut}</Badge></span></li>))}</ul>}
                </Carte>
              </div>
              <Carte titre="Équipements par emplacement">
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
                  {Object.entries(j.equipements_par_emplacement).map(([lieu, eqs]) => {
                    const [type, idLieu] = lieu.split(":");
                    const nom = type === "lot" ? `Lot ${j.lots.find((l) => String(l.id) === idLieu)?.reference ?? idLieu}`
                      : type === "niveau" ? `Niveau ${j.niveaux.find((n) => String(n.id) === idLieu)?.numero ?? idLieu}` : "Parties communes";
                    return (
                      <div key={lieu} className="rounded-xl border border-slate-200 p-3">
                        <p className="mb-2 text-sm font-semibold">{nom}</p>
                        <ul className="space-y-1 text-sm">{eqs.map((e) => <li key={e.id} className="flex justify-between gap-2"><span>{e.nom}</span><Badge ton={tonEtat(e.etat)}>{e.etat.replace("_", " ")}</Badge></li>)}</ul>
                      </div>
                    );
                  })}
                </div>
              </Carte>
            </>
          )}
        </Etat>
      )}
    </div>
  );
}
