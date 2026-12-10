import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, dateFr, montant, ouvrirDocument } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useApi } from "../lib/useApi";
import { useEnvoi } from "../lib/useEnvoi";
import type { Bien } from "../lib/types";
import { Badge, Bouton, Carte, classeCarteLien, Champ, Etat, Indicateur, classeSaisie } from "../components/ui";
import { useDialogue } from "../components/Dialogue";

interface BailResume {
  id: number; reference: string; bien_id: number; bien_titre?: string; locataire_nom: string; loyer_mensuel: number;
  charges_mensuelles: number; devise: string; statut: string; impaye: number; echeances_en_retard: number; je_gere: boolean;
}
interface Echeance {
  id: number; periode: string; debut: string; fin: string; date_limite: string; loyer: number; charges: number;
  montant_du: number; montant_paye: number; reste: number; statut: string; quittance_numero?: string;
}
interface Bail extends BailResume {
  bailleur_nom: string; locataire_telephone?: string; locataire_email?: string; depot_garantie?: number;
  date_debut: string; date_fin?: string; jour_echeance: number; motif_resiliation?: string;
  bien?: { id: number; reference: string; titre: string; adresse?: string; ville?: string };
  soldes: { total_du: number; total_paye: number; impaye: number; echeances_en_retard: number; montant_en_retard: number };
  echeances: Echeance[];
  encaissements: { id: number; echeance_id: number; montant: number; date_paiement: string; mode: string; reference?: string }[];
}
interface TableauLoyers {
  baux_actifs: number; devises: string[]; attendu_mois: number; encaisse_mois: number;
  taux_recouvrement_mois: number | null; impaye_total: number; echeances_en_retard: number; avertissement?: string;
}

const TON_ECHEANCE = { payee: "vert", en_retard: "rouge", partielle: "ambre", a_payer: "gris" } as const;
const LIBELLE_ECHEANCE: Record<string, string> = { payee: "Payée", en_retard: "En retard", partielle: "Partielle", a_payer: "À payer" };
const MODES = [["mobile_money", "Mobile Money"], ["especes", "Espèces"], ["virement", "Virement"], ["cheque", "Chèque"], ["autre", "Autre"]];
const mois = (iso: string) => new Date(iso).toLocaleDateString("fr-FR", { month: "long", year: "numeric" });

export function Locations() {
  const { organisation } = useAuth();
  const q = organisation ? `?organisation_id=${organisation.id}` : "";
  const liste = useApi<BailResume[]>(`/location/baux${q}`);
  const tdb = useApi<TableauLoyers>(`/location/tableau-de-bord${q}`);
  const [creation, setCreation] = useState(false);
  const devise = tdb.donnees?.devises[0] ?? "XOF";
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">Gestion locative</h1>
        <Bouton onClick={() => setCreation((c) => !c)}>{creation ? "Fermer" : "Nouveau bail"}</Bouton>
      </div>
      {tdb.donnees && (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Indicateur libelle="Baux actifs" valeur={tdb.donnees.baux_actifs} />
          <Indicateur libelle="Attendu ce mois" valeur={montant(tdb.donnees.attendu_mois, devise)} />
          <Indicateur libelle="Encaissé ce mois" valeur={montant(tdb.donnees.encaisse_mois, devise)}
            aide={tdb.donnees.taux_recouvrement_mois != null ? `${tdb.donnees.taux_recouvrement_mois} % recouvré` : undefined} />
          <Indicateur libelle="Impayés cumulés" valeur={montant(tdb.donnees.impaye_total, devise)}
            aide={`${tdb.donnees.echeances_en_retard} échéance(s) en retard`} />
        </div>
      )}
      {tdb.donnees?.avertissement && <p className="text-sm text-amber-700">{tdb.donnees.avertissement}</p>}
      {creation && <NouveauBail organisationId={organisation?.id} onCree={() => { setCreation(false); liste.recharger(); tdb.recharger(); }} />}
      <Etat chargement={liste.chargement} erreur={liste.erreur} vide={liste.donnees?.length === 0}>
        <div className="rezi-cascade grid grid-cols-1 gap-3 md:grid-cols-2">
          {liste.donnees?.map((b) => (
            <Link key={b.id} to={`/locations/${b.id}`} className={`${classeCarteLien} p-4`}>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold">{b.bien_titre ?? `Bien ${b.bien_id}`}</span>
                <Badge ton={b.statut === "actif" ? "encre" : "gris"}>{b.statut}</Badge>
              </div>
              <p className="mt-1 text-sm text-stone-500">{b.reference} · {b.locataire_nom}</p>
              <p className="mt-2 text-sm tabular-nums">{montant(b.loyer_mensuel + b.charges_mensuelles, b.devise)} / mois</p>
              {b.impaye > 0 && (
                <p className="mt-1 text-sm font-medium text-rose-700">
                  Impayé : {montant(b.impaye, b.devise)}{b.echeances_en_retard ? ` · ${b.echeances_en_retard} en retard` : ""}
                </p>
              )}
            </Link>
          ))}
        </div>
      </Etat>
    </div>
  );
}

function NouveauBail({ organisationId, onCree }: { organisationId?: number; onCree: () => void }) {
  const biens = useApi<Bien[]>("/biens/?mes_biens=true&limit=200");
  const louables = (biens.donnees ?? []).filter((b) => b.mode === "location" || b.mode === "vente_location");
  const [f, setF] = useState({
    bien_id: "", locataire_nom: "", locataire_telephone: "", locataire_email: "", bailleur_nom: "",
    loyer_mensuel: "", charges_mensuelles: "0", depot_garantie: "", date_debut: new Date().toISOString().slice(0, 10),
    date_fin: "", jour_echeance: "5",
  });
  const [erreur, setErreur] = useState<string | null>(null);
  const { envoi, lancer } = useEnvoi();
  const maj = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    const v = e.target.value;
    setF((x) => {
      const suite = { ...x, [k]: v };
      if (k === "bien_id") {
        const b = louables.find((y) => String(y.id) === v);
        if (b?.loyer_mensuel && !x.loyer_mensuel) suite.loyer_mensuel = String(b.loyer_mensuel);
      }
      return suite;
    });
  };
  const envoyer = async (e: React.FormEvent) => {
    e.preventDefault();
    setErreur(null);
    const vide = (s: string) => (s.trim() ? s.trim() : null);
    await lancer(async (cle) => { try {
      await api("/location/baux", { method: "POST", cle, json: {
        bien_id: Number(f.bien_id), organisation_id: organisationId ?? null, locataire_nom: f.locataire_nom,
        locataire_telephone: vide(f.locataire_telephone), locataire_email: vide(f.locataire_email), bailleur_nom: vide(f.bailleur_nom),
        loyer_mensuel: f.loyer_mensuel, charges_mensuelles: f.charges_mensuelles || "0", depot_garantie: vide(f.depot_garantie),
        date_debut: f.date_debut, date_fin: vide(f.date_fin), jour_echeance: Number(f.jour_echeance),
      } });
      onCree();
    } catch (err) { setErreur((err as Error).message); } });
  };
  return (
    <Carte titre="Nouveau bail">
      <form onSubmit={envoyer} className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <Champ libelle="Bien loué *">
          <select required className={classeSaisie} value={f.bien_id} onChange={maj("bien_id")}>
            <option value="">{biens.chargement ? "Chargement…" : louables.length ? "Choisir un bien" : "Aucun bien en location"}</option>
            {louables.map((b) => <option key={b.id} value={b.id}>{b.reference} — {b.titre}</option>)}
          </select>
        </Champ>
        <Champ libelle="Locataire (nom complet) *"><input required minLength={2} className={classeSaisie} value={f.locataire_nom} onChange={maj("locataire_nom")} /></Champ>
        <Champ libelle="Téléphone du locataire"><input type="tel" className={classeSaisie} value={f.locataire_telephone} onChange={maj("locataire_telephone")} /></Champ>
        <Champ libelle="E-mail du locataire (relie son compte REZI)"><input type="email" className={classeSaisie} value={f.locataire_email} onChange={maj("locataire_email")} /></Champ>
        <Champ libelle="Bailleur (si différent du propriétaire du compte)"><input className={classeSaisie} value={f.bailleur_nom} onChange={maj("bailleur_nom")} /></Champ>
        <Champ libelle="Loyer mensuel *"><input required inputMode="decimal" className={classeSaisie} value={f.loyer_mensuel} onChange={maj("loyer_mensuel")} /></Champ>
        <Champ libelle="Charges mensuelles"><input inputMode="decimal" className={classeSaisie} value={f.charges_mensuelles} onChange={maj("charges_mensuelles")} /></Champ>
        <Champ libelle="Dépôt de garantie"><input inputMode="decimal" className={classeSaisie} value={f.depot_garantie} onChange={maj("depot_garantie")} /></Champ>
        <Champ libelle="Début du bail *"><input required type="date" className={classeSaisie} value={f.date_debut} onChange={maj("date_debut")} /></Champ>
        <Champ libelle="Fin (vide : durée indéterminée)"><input type="date" className={classeSaisie} value={f.date_fin} onChange={maj("date_fin")} /></Champ>
        <Champ libelle="Jour limite de paiement (1 à 28)"><input type="number" min={1} max={28} className={classeSaisie} value={f.jour_echeance} onChange={maj("jour_echeance")} /></Champ>
        <div className="flex items-end gap-3 md:col-span-2">
          <Bouton type="submit" disabled={envoi}>{envoi ? "Enregistrement…" : "Enregistrer le bail"}</Bouton>
          {erreur && <p role="alert" className="text-sm text-rose-700">{erreur}</p>}
        </div>
      </form>
    </Carte>
  );
}

export function DetailBail() {
  const { id } = useParams();
  const { donnees: b, erreur, chargement, recharger } = useApi<Bail>(`/location/baux/${id}`);
  const [message, setMessage] = useState<{ ok: boolean; texte: string } | null>(null);
  const [p, setP] = useState({ montant: "", date_paiement: new Date().toISOString().slice(0, 10), mode: "mobile_money", reference: "" });
  const paiement = useEnvoi();
  const encaisser = (e: React.FormEvent) => {
    e.preventDefault();
    paiement.lancer(async (cle) => { try {
      const r = await api<{ quittances: string[] }>(`/location/baux/${id}/encaissements`, { method: "POST", cle,
        json: { ...p, reference: p.reference.trim() || null } });
      paiement.nouvelleSaisie();   // paiement suivant : nouvelle clé (le même, renvoyé, n'est compté qu'une fois)
      setP((x) => ({ ...x, montant: "", reference: "" }));
      setMessage({ ok: true, texte: r.quittances.length ? `Paiement enregistré — quittance ${r.quittances.join(", ")}` : "Paiement enregistré" });
      recharger();
    } catch (err) { setMessage({ ok: false, texte: (err as Error).message }); } });
  };
  const { saisir } = useDialogue();
  const resilier = async () => {
    const v = await saisir({ titre: "Résilier le bail", danger: true, bouton: "Résilier",
      message: "Les échéances déjà émises restent dues ; aucune nouvelle échéance après la date de fin.",
      champs: [{ nom: "date_fin", libelle: "Date de fin", type: "date", requis: true },
               { nom: "motif", libelle: "Motif", type: "textarea", requis: true }] });
    if (!v) return;
    const { date_fin, motif } = v;
    try { await api(`/location/baux/${id}/resilier`, { method: "POST", json: { date_fin, motif } }); recharger(); }
    catch (err) { setMessage({ ok: false, texte: (err as Error).message }); }
  };
  const quittance = (e: Echeance) => ouvrirDocument(`/location/echeances/${e.id}/quittance`)
    .catch((err) => setMessage({ ok: false, texte: (err as Error).message }));
  return (
    <Etat chargement={chargement} erreur={erreur}>
      {b && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-sm text-stone-500">{b.reference} · {b.bien?.reference}</p>
              <h1 className="text-2xl font-semibold">{b.bien?.titre}</h1>
              <p className="text-sm text-stone-500">{[b.bien?.adresse, b.bien?.ville].filter(Boolean).join(", ")}</p>
            </div>
            <div className="text-right">
              <Badge ton={b.statut === "actif" ? "encre" : "gris"}>{b.statut}</Badge>
              {b.je_gere && b.statut === "actif" && <div className="mt-2"><Bouton variante="danger" onClick={resilier}>Résilier</Bouton></div>}
            </div>
          </div>
          {message && <p role="status" className={`text-sm ${message.ok ? "text-emerald-700" : "text-rose-700"}`}>{message.texte}</p>}
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Indicateur libelle="Loyer + charges" valeur={montant(b.loyer_mensuel + b.charges_mensuelles, b.devise)} />
            <Indicateur libelle="Total payé" valeur={montant(b.soldes.total_paye, b.devise)} />
            <Indicateur libelle="Reste dû" valeur={montant(b.soldes.impaye, b.devise)} />
            <Indicateur libelle="En retard" valeur={montant(b.soldes.montant_en_retard, b.devise)} aide={`${b.soldes.echeances_en_retard} échéance(s)`} />
          </div>
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
            <Carte titre="Échéancier" className="lg:col-span-2">
              <ul className="divide-y divide-stone-100 sm:hidden">
                {b.echeances.map((e) => (
                  <li key={e.id} className="flex items-center justify-between gap-3 py-3 text-sm">
                    <div className="min-w-0">
                      <p className="font-medium capitalize">{mois(e.periode)}{e.debut.slice(8) !== "01" ? " (prorata)" : ""}</p>
                      <p className="text-stone-500 tabular-nums">
                        {montant(e.montant_du, b.devise)}{e.reste > 0 && e.montant_paye > 0 ? ` · reste ${montant(e.reste, b.devise)}` : ""} · avant le {dateFr(e.date_limite)}
                      </p>
                    </div>
                    <div className="flex shrink-0 flex-col items-end gap-1">
                      <Badge ton={TON_ECHEANCE[e.statut as keyof typeof TON_ECHEANCE] ?? "gris"}>{LIBELLE_ECHEANCE[e.statut] ?? e.statut}</Badge>
                      {e.quittance_numero && <button className="min-h-11 px-1 text-ambre-700 underline" onClick={() => quittance(e)}>Quittance</button>}
                    </div>
                  </li>
                ))}
              </ul>
              <div className="hidden overflow-x-auto sm:block">
                <table className="w-full text-sm">
                  <thead><tr className="text-left text-stone-500"><th className="py-2">Période</th><th>Limite</th><th className="text-right">Dû</th><th className="text-right">Payé</th><th>Statut</th><th /></tr></thead>
                  <tbody>
                    {b.echeances.map((e) => (
                      <tr key={e.id} className="border-t border-stone-100">
                        <td className="py-2 capitalize">{mois(e.periode)}{e.debut.slice(8) !== "01" ? " (prorata)" : ""}</td>
                        <td>{dateFr(e.date_limite)}</td>
                        <td className="text-right tabular-nums">{montant(e.montant_du, b.devise)}</td>
                        <td className="text-right tabular-nums">{montant(e.montant_paye, b.devise)}</td>
                        <td><Badge ton={TON_ECHEANCE[e.statut as keyof typeof TON_ECHEANCE] ?? "gris"}>{LIBELLE_ECHEANCE[e.statut] ?? e.statut}</Badge></td>
                        <td className="text-right">{e.quittance_numero && <button className="text-ambre-700 underline" onClick={() => quittance(e)}>Quittance</button>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Carte>
            <div className="space-y-5">
              {b.je_gere && b.soldes.impaye > 0 && (
                <Carte titre="Enregistrer un paiement reçu">
                  <form onSubmit={encaisser} className="space-y-3">
                    <Champ libelle="Montant *"><input required inputMode="decimal" className={classeSaisie} value={p.montant} onChange={(e) => setP({ ...p, montant: e.target.value })} /></Champ>
                    <Champ libelle="Date du paiement *"><input required type="date" className={classeSaisie} value={p.date_paiement} onChange={(e) => setP({ ...p, date_paiement: e.target.value })} /></Champ>
                    <Champ libelle="Mode">
                      <select className={classeSaisie} value={p.mode} onChange={(e) => setP({ ...p, mode: e.target.value })}>
                        {MODES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                      </select>
                    </Champ>
                    <Champ libelle="Référence (n° de transaction, de chèque…)"><input className={classeSaisie} value={p.reference} onChange={(e) => setP({ ...p, reference: e.target.value })} /></Champ>
                    <Bouton type="submit" disabled={paiement.envoi}>{paiement.envoi ? "Enregistrement…" : "Enregistrer"}</Bouton>
                    <p className="text-xs text-stone-500">Imputé aux échéances les plus anciennes. Une échéance soldée reçoit sa quittance.</p>
                  </form>
                </Carte>
              )}
              <Carte titre="Bail">
                <dl className="space-y-1 text-sm">
                  <div><dt className="inline text-stone-500">Bailleur : </dt><dd className="inline">{b.bailleur_nom}</dd></div>
                  <div><dt className="inline text-stone-500">Locataire : </dt><dd className="inline">{b.locataire_nom}{b.locataire_telephone ? ` · ${b.locataire_telephone}` : ""}</dd></div>
                  <div><dt className="inline text-stone-500">Début : </dt><dd className="inline">{dateFr(b.date_debut)}</dd></div>
                  <div><dt className="inline text-stone-500">Fin : </dt><dd className="inline">{b.date_fin ? dateFr(b.date_fin) : "indéterminée"}</dd></div>
                  <div><dt className="inline text-stone-500">Paiement avant le : </dt><dd className="inline">{b.jour_echeance} du mois</dd></div>
                  {b.depot_garantie != null && <div><dt className="inline text-stone-500">Dépôt de garantie : </dt><dd className="inline">{montant(b.depot_garantie, b.devise)}</dd></div>}
                  {b.motif_resiliation && <div><dt className="inline text-stone-500">Résiliation : </dt><dd className="inline">{b.motif_resiliation}</dd></div>}
                </dl>
              </Carte>
            </div>
          </div>
        </div>
      )}
    </Etat>
  );
}
