import { MoveRight } from "lucide-react";
import { useState } from "react";
import { api, dateFr, montant } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useApi } from "../lib/useApi";
import { useEnvoi } from "../lib/useEnvoi";
import type { Client, Opportunite } from "../lib/types";
import { Badge, Bouton, Carte, Champ, Etat, classeSaisie } from "../components/ui";
import { useDialogue } from "../components/Dialogue";

const ETAPES = [
  ["decouverte", "Découverte"], ["visite", "Visite"], ["offre", "Offre"], ["negociation", "Négociation"],
  ["accord", "Accord"], ["gagnee", "Gagnée"], ["perdue", "Perdue"],
] as const;

export function Crm() {
  const { organisation } = useAuth();
  const [onglet, setOnglet] = useState<"pipeline" | "clients" | "agenda">("pipeline");
  if (!organisation) return <p className="text-sm text-stone-500">Créez ou choisissez d'abord une organisation.</p>;
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">CRM</h1>
        <div role="tablist" className="flex rounded-xl bg-stone-100 p-1 text-sm">
          {(["pipeline", "clients", "agenda"] as const).map((o) => (
            <button key={o} role="tab" aria-selected={onglet === o} onClick={() => setOnglet(o)}
              className={`rounded-lg px-3 py-1.5 capitalize ${onglet === o ? "bg-white font-medium shadow-sm" : "text-stone-600"}`}>{o}</button>
          ))}
        </div>
      </div>
      {onglet === "pipeline" && <Pipeline org={organisation.id} />}
      {onglet === "clients" && <Clients org={organisation.id} />}
      {onglet === "agenda" && <Agenda org={organisation.id} />}
    </div>
  );
}

function Pipeline({ org }: { org: number }) {
  const { donnees, erreur, chargement, recharger } = useApi<Opportunite[]>(`/crm/${org}/opportunites`);
  const [msg, setMsg] = useState<string | null>(null);
  const { saisir } = useDialogue();
  const avancer = async (o: Opportunite, etape: string) => {
    const corps: Record<string, unknown> = { etape };
    if (etape === "gagnee") {
      const v = await saisir({ titre: "Affaire gagnée", message: o.titre, bouton: "Enregistrer", champs: [
        { nom: "montant_final", libelle: "Montant final", type: "number", requis: true },
        { nom: "commission", libelle: "Commission", type: "number" }] });
      if (!v) return;
      corps.montant_final = v.montant_final;
      corps.commission = v.commission || null;
    }
    if (etape === "perdue") {
      const v = await saisir({ titre: "Affaire perdue", message: o.titre, bouton: "Enregistrer", danger: true,
        champs: [{ nom: "motif", libelle: "Motif de perte", type: "textarea", requis: true }] });
      if (!v) return;
      corps.motif_perte = v.motif;
    }
    try { await api(`/crm/${org}/opportunites/${o.id}/etape`, { method: "POST", json: corps }); recharger(); }
    catch (e) { setMsg((e as Error).message); }
  };
  return (
    <Etat chargement={chargement} erreur={erreur}>
      {msg && <p role="alert" className="mb-3 rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{msg}</p>}
      {/* Défilement horizontal sur mobile, colonnes sur grand écran */}
      <div className="-mx-4 flex snap-x gap-3 overflow-x-auto px-4 pb-2 md:mx-0 md:px-0">
        {ETAPES.map(([cle, libelle], i) => {
          const items = donnees?.filter((o) => o.etape === cle) ?? [];
          return (
            <div key={cle} className="w-72 shrink-0 snap-start rounded-2xl bg-stone-100 p-3">
              <p className="mb-2 flex justify-between text-sm font-semibold">{libelle}<span className="text-stone-500">{items.length}</span></p>
              <div className="space-y-2">
                {items.map((o) => (
                  <article key={o.id} className="rounded-xl bg-white p-3 text-sm shadow-sm">
                    <p className="font-medium">{o.titre}</p>
                    <p className="tabular-nums text-stone-600">{montant(o.montant_final ?? o.montant_estime, o.devise)}</p>
                    {o.probabilite != null && <Badge>{o.probabilite} %</Badge>}
                    {!["gagnee", "perdue"].includes(o.etape) && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {i < 5 && <button className="rounded-lg bg-ambre-50 px-2 py-1 text-xs text-ambre-700" onClick={() => avancer(o, ETAPES[i + 1][0])}><span className="inline-flex items-center gap-1"><MoveRight size={13} aria-hidden />{ETAPES[i + 1][1]}</span></button>}
                        <button className="rounded-lg bg-emerald-50 px-2 py-1 text-xs text-emerald-700" onClick={() => avancer(o, "gagnee")}>Gagnée</button>
                        <button className="rounded-lg bg-rose-50 px-2 py-1 text-xs text-rose-700" onClick={() => avancer(o, "perdue")}>Perdue</button>
                      </div>
                    )}
                  </article>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </Etat>
  );
}

function Clients({ org }: { org: number }) {
  const [q, setQ] = useState("");
  const { donnees, erreur, chargement, recharger } = useApi<Client[]>(`/crm/${org}/clients${q ? `?q=${encodeURIComponent(q)}` : ""}`);
  const [f, setF] = useState({ nom: "", prenom: "", telephone: "", email: "", type: "prospect" });
  const [msg, setMsg] = useState<string | null>(null);
  const { envoi, lancer, nouvelleSaisie } = useEnvoi();
  const creer = (e: React.FormEvent) => {
    e.preventDefault();
    lancer(async (cle) => { try {
      await api(`/crm/${org}/clients`, { method: "POST", cle, json: { nom: f.nom, prenom: f.prenom || null, telephone: f.telephone || null,
        email: f.email || null, types: [f.type], source: "saisie", consentement_contact: true } });
      setF({ nom: "", prenom: "", telephone: "", email: "", type: "prospect" });
      setMsg(null);
      nouvelleSaisie();   // client suivant : nouvelle clé
      recharger();
    } catch (err) { setMsg((err as Error).message); } });
  };
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
      <Carte titre="Clients" className="lg:col-span-2" action={<input aria-label="Rechercher un client" placeholder="Rechercher…" className={`${classeSaisie} w-48`} value={q} onChange={(e) => setQ(e.target.value)} />}>
        <Etat chargement={chargement} erreur={erreur} vide={donnees?.length === 0}>
          <ul className="divide-y divide-stone-100">
            {donnees?.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
                <span className="font-medium">{c.raison_sociale || [c.prenom, c.nom].filter(Boolean).join(" ")}</span>
                <span className="text-stone-500">{c.telephone || c.email}</span>
                <span className="flex gap-1">{c.types.map((t) => <Badge key={t} ton="encre">{t}</Badge>)}</span>
              </li>
            ))}
          </ul>
        </Etat>
      </Carte>
      <Carte titre="Nouveau client">
        <form onSubmit={creer} className="space-y-3">
          <Champ libelle="Nom"><input className={classeSaisie} required value={f.nom} onChange={(e) => setF({ ...f, nom: e.target.value })} /></Champ>
          <Champ libelle="Prénom"><input className={classeSaisie} value={f.prenom} onChange={(e) => setF({ ...f, prenom: e.target.value })} /></Champ>
          <Champ libelle="Téléphone"><input className={classeSaisie} type="tel" value={f.telephone} onChange={(e) => setF({ ...f, telephone: e.target.value })} /></Champ>
          <Champ libelle="Email"><input className={classeSaisie} type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Champ>
          <Champ libelle="Profil"><select className={classeSaisie} value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>
            {["prospect", "acheteur", "locataire", "vendeur", "proprietaire", "investisseur"].map((t) => <option key={t}>{t}</option>)}</select></Champ>
          {msg && <p role="alert" className="text-sm text-rose-700">{msg}</p>}
          <Bouton type="submit" className="w-full" disabled={envoi}>{envoi ? "Ajout…" : "Ajouter"}</Bouton>
        </form>
      </Carte>
    </div>
  );
}

interface Rdv { id: number; type: string; debut: string; lieu?: string; statut: string; client_id: number; bien_id?: number }

function Agenda({ org }: { org: number }) {
  const { donnees, erreur, chargement } = useApi<Rdv[]>(`/crm/${org}/rendez-vous?debut=${new Date(Date.now() - 86400000).toISOString()}`);
  return (
    <Carte titre="Rendez-vous à venir">
      <Etat chargement={chargement} erreur={erreur} vide={donnees?.length === 0}>
        <ul className="divide-y divide-stone-100 text-sm">
          {donnees?.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
              <span className="font-medium capitalize">{r.type}</span>
              <span>{dateFr(r.debut)} {new Date(r.debut).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}</span>
              <span className="text-stone-500">{r.lieu ?? ""}</span>
              <Badge ton={r.statut === "realise" ? "vert" : r.statut === "annule" ? "rouge" : "ambre"}>{r.statut}</Badge>
            </li>
          ))}
        </ul>
      </Etat>
    </Carte>
  );
}
